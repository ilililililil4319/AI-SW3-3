"""git status와 git diff를 실행해 변경 사항을 모은다. 저장소를 바꾸는 명령은 쓰지 않는다."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import AppError

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # Git이 정해 둔 '빈 폴더'의 번호


@dataclass
class Changes:
    branch: str
    files: list[str]  # git status의 "상태 경로"
    untracked: list[str]
    diff: str
    source: str  # 무엇을 비교했는지


def _git(*args: str) -> str:
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=false", *args], capture_output=True)
    except FileNotFoundError:
        raise AppError("git이 설치되어 있지 않습니다.") from None
    if done.returncode != 0:
        raise AppError(f"git {args[0]} 실패: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout.decode("utf-8", "replace")


def _diff(*args: str) -> str:
    return _git("diff", "--no-color", "--no-ext-diff", *args)


def collect(for_pr: bool = False, base: str = "main") -> Changes:
    if not Path(".git").exists():
        raise AppError("여기는 Git 저장소의 맨 위 폴더가 아닙니다.", "cd로 프로젝트 폴더에 들어간 뒤 실행하세요.")

    head, *lines = _git("status", "--porcelain", "--branch").splitlines()
    fresh = head.startswith("## No commits yet on ")
    branch = head.removeprefix("## No commits yet on ").removeprefix("## ").split("...")[0]
    untracked = [line[3:] for line in lines if line.startswith("??")]
    files = [line for line in lines if not line.startswith("??")]

    if for_pr:
        if fresh:
            raise AppError("아직 커밋이 없어서 PR을 만들 수 없습니다.")
        try:
            diff = _diff("--merge-base", base)
        except AppError as error:
            raise AppError(f"기준 브랜치 {base}와 비교하지 못했습니다. ({error})", "--base로 기준 브랜치를 적으세요.") from None
        source = f"{base}에서 갈라진 뒤의 변경"
    elif any(line[0] != " " for line in files):
        # git add 한 것이 있으면 다음 커밋에 들어갈 그 부분만 본다.
        diff, source = _diff("--cached", *([EMPTY_TREE] if fresh else [])), "git add 한 변경"
        files = [line for line in files if line[0] != " "]
    else:
        diff, source = _diff(), "아직 git add 하지 않은 변경"
    return Changes(branch, files, untracked, diff, source)
