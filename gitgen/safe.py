"""안전 모드: AI에게 보내기 전에 비밀을 가리고, 보내는 양을 줄인다."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fnmatch import fnmatch

from . import AppError

SKIP_FILES = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
              "package-lock.json", "yarn.lock", "poetry.lock", "uv.lock"]

RULES = [
    ("비밀 키", r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"),
    ("API 키", r"\b(?:AIza[\w-]{30,}|AQ\.[\w-]{20,}|sk-[\w-]{16,}|gh[opusr]_\w{20,}|github_pat_\w{20,}|"
               r"(?:AKIA|ASIA)[A-Z0-9]{16}|xox[abprs]-[\w-]{10,}|sb_secret_[\w-]{10,})"),
    ("로그인 토큰", r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"),
    ("주소 속 비밀번호", r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)"),
    ("이메일", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    ("주민등록번호", r"(?<!\d)\d{6}-[1-8]\d{6}(?!\d)"),
    ("전화번호", r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"),
]
# password = "값" 모양: 이름은 남기고 값만 가린다. 값이 함수나 변수 이름이면 비밀이 아니므로 따옴표를 요구한다.
ASSIGN = re.compile(r"""(?i)([\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)["']?\s*[:=]\s*)(["'])(?!\2)[^"'\n]+\2""")
# .env 모양: 대문자 이름=값 (따옴표 없음)
ENV_LINE = re.compile(r"""(?m)^([+\- ]?(?:export )?[A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|KEY)=)(?!["'$\s])\S+""")


@dataclass
class Report:
    masked: dict[str, int] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    files_total: int = 0
    files_sent: int = 0
    lines_total: int = 0
    lines_sent: int = 0

    @property
    def cut(self) -> bool:
        return self.files_sent < self.files_total or self.lines_sent < self.lines_total


def mask(text: str, extra: list[str], report: Report) -> str:
    rules = [(name, pattern, re.DOTALL) for name, pattern in RULES] + [("추가 규칙", pattern, 0) for pattern in extra]
    for name, pattern, flags in rules:
        try:
            text, count = re.subn(pattern, f"[가림:{name}]", text, flags=flags)
        except re.error as error:
            raise AppError(f"mask_patterns의 정규표현식이 잘못되었습니다: {pattern} ({error})") from None
        if count:
            report.masked[name] = report.masked.get(name, 0) + count
    for pattern, new in ((ASSIGN, r"\1\2[가림:비밀 값]\2"), (ENV_LINE, r"\1[가림:비밀 값]")):
        text, count = pattern.subn(new, text)
        if count:
            report.masked["비밀 값"] = report.masked.get("비밀 값", 0) + count
    return text


def split_files(diff: str) -> list[str]:
    return [part for part in re.split(r"(?m)^(?=diff --git )", diff) if part.strip()]


def file_name(chunk: str) -> str:
    first = chunk.splitlines()[0]
    return first.rsplit(" b/", 1)[-1].rstrip('"')


def is_secret_file(path: str) -> bool:
    name = path.rstrip("/").rsplit("/", 1)[-1]
    return any(fnmatch(name, pattern) for pattern in SKIP_FILES)


def protect(diff: str, max_files: int, max_lines: int, extra: list[str]) -> tuple[str, Report]:
    """파일 제외 → 가리기 → 자르기 순서. 자르기를 먼저 하면 반쪽 난 비밀을 못 찾을 수 있다."""
    report = Report()
    chunks = split_files(diff)
    report.files_total = len(chunks)
    report.lines_total = sum(len(chunk.splitlines()) for chunk in chunks)
    allowed = []
    for chunk in chunks:
        if is_secret_file(file_name(chunk)):
            report.skipped.append(file_name(chunk))
        else:
            allowed.append(mask(chunk, extra, report).splitlines())
    sent = []
    for lines in allowed[:max_files]:
        room = max_lines - report.lines_sent
        if room <= 0:
            break
        sent += lines[:room]
        report.files_sent += 1
        report.lines_sent += len(lines[:room])
    return "\n".join(sent), report
