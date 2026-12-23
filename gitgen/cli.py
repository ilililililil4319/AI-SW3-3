"""명령줄: 옵션을 읽고 수집 → 가리기 → AI 호출 → 다듬기 → 출력 순서로 잇는다."""
from __future__ import annotations

import argparse
import sys

from . import AppError, ai, convention, git, polish, prompts, safe


def info(text: str, tag: str = "INFO") -> None:
    print(f"[{tag}] {text}", file=sys.stderr, flush=True)


def number(kind, low, high):
    def read(text: str):
        try:
            value = kind(text)
        except ValueError:
            value = None
        if value is None or not low <= value <= high:
            raise argparse.ArgumentTypeError(f"{low}부터 {high} 사이의 숫자를 적으세요.")
        return value
    return read


def parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--model", "-model", default=ai.DEFAULT_MODEL, help="AI 모델 (기본: %(default)s)")
    shared.add_argument("--temperature", "-temperature", type=number(float, 0, 2), default=0.3, help="0이면 늘 비슷하게, 높을수록 다양하게 (기본: %(default)s)")
    shared.add_argument("--max-tokens", "-max-tokens", type=number(int, 1, 65536), default=2048, help="답의 최대 길이 (기본: %(default)s)")
    shared.add_argument("--why", default="", help="왜 바꿨는지 한 문장. diff에는 이유가 없으므로 적으면 품질이 좋아진다")
    shared.add_argument("--convention", help=f"팀 규칙 파일 (기본: {convention.DEFAULT_FILE}이 있으면 사용)")
    shared.add_argument("--safe-mode", action=argparse.BooleanOptionalAction, default=True, help="비밀을 가리고 양을 제한 (기본: 켜짐, 끄기: --no-safe-mode)")
    shared.add_argument("--max-files", type=number(int, 1, 1000), default=10, help="안전 모드에서 보낼 최대 파일 수 (기본: %(default)s)")
    shared.add_argument("--max-lines", type=number(int, 1, 100000), default=200, help="안전 모드에서 보낼 최대 줄 수 (기본: %(default)s)")
    shared.add_argument("--dry-run", action="store_true", help="AI를 부르지 않고 보낼 내용만 보여 준다")

    top = argparse.ArgumentParser(prog="main.py", description="Git 변경 사항으로 커밋 메시지와 PR 초안을 만듭니다.")
    commands = top.add_subparsers(dest="command", required=True, metavar="commit|pr")
    commands.add_parser("commit", parents=[shared], help="커밋 메시지 만들기")
    pr = commands.add_parser("pr", parents=[shared], help="PR 제목과 본문 만들기")
    pr.add_argument("--base", default="main", help="PR을 합칠 브랜치 (기본: %(default)s)")
    return top


def run(args: argparse.Namespace) -> int:
    is_pr = args.command == "pr"
    team = convention.load(args.convention)
    changes = git.collect(is_pr, args.base if is_pr else "")
    if not changes.diff.strip():
        if changes.untracked:
            info(f"새 파일 {len(changes.untracked)}개는 git add를 해야 내용을 읽을 수 있습니다: {', '.join(changes.untracked[:5])}")
        info("변경 사항이 없습니다. 만들지 않고 종료합니다.")
        return 0

    info(f"현재 브랜치: {changes.branch}")
    info(f"Git status 수집 완료: 변경 {len(changes.files)}개, 새 파일 {len(changes.untracked)}개")
    info(f"Git diff 수집 완료: {len(safe.split_files(changes.diff))}개 파일, {len(changes.diff.splitlines())}줄 ({changes.source})")

    files, diff, why, report = changes.files, changes.diff, args.why, None
    if args.safe_mode:
        diff, report = safe.protect(diff, args.max_files, args.max_lines, team.mask_patterns)
        files = safe.mask("\n".join(files), team.mask_patterns, report).splitlines()
        why = safe.mask(why, team.mask_patterns, report)
        masked = ", ".join(f"{name} {count}곳" for name, count in report.masked.items()) or "없음"
        info(f"안전 모드 켜짐: {report.files_sent}/{report.files_total}개 파일, {report.lines_sent}/{report.lines_total}줄 전송")
        info(f"가린 것: {masked}")
        if report.skipped:
            info(f"보내지 않는 파일: {', '.join(report.skipped)}")
        if not diff:
            raise AppError("안전 모드에서 보낼 수 있는 변경이 없습니다.", "비밀 파일이 커밋에 들어가지 않는지 확인하세요.")
    else:
        info("안전 모드 꺼짐: diff 전체를 가리지 않고 보냅니다.", "WARN")

    system = prompts.system(args.command, team)
    text = prompts.user(changes, files, diff, why, report)
    if args.dry_run:
        print(f"--- System ---\n{system}\n--- User ---\n{text}\n--------------")
        info("보낼 내용만 보여 줬습니다. AI API 호출 0회", "DONE")
        return 0

    key = ai.read_key()
    schema = prompts.PR_SCHEMA if is_pr else prompts.COMMIT_SCHEMA
    info(f"AI API 요청 중... (모델 {args.model}, temperature {args.temperature}, max tokens {args.max_tokens})")
    answer, usage = ai.generate(key, args.model, ai.build_payload(system, text, schema, args.temperature, args.max_tokens))
    if is_pr:
        title, body, notes = polish.pull_request(answer, team)
    else:
        title, body, notes = polish.commit(answer, team)
    info(f"AI API 호출 1회, 토큰 {usage.get('totalTokenCount', '알 수 없음')}개")
    info("초안 생성 완료", "DONE")

    if is_pr:
        print(f"--- PR Title ---\n{title}\n\n--- PR Body ---\n{body}\n----------------")
    else:
        print(f"--- Commit Message ---\n{title}" + (f"\n\n{body}" if body else "") + "\n----------------------")
    for note in notes:
        info(note, "CHECK")
    info("AI가 쓴 초안입니다. 읽고 고친 뒤 사용하세요.", "CHECK")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        return run(args)
    except AppError as error:
        info(str(error), "ERROR")
        if error.hint:
            info(error.hint, "HINT")
        return 1
    except KeyboardInterrupt:
        info("중단했습니다.")
        return 130
