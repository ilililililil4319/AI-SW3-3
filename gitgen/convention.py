"""팀 규칙 파일(.ai-gitgen.json)을 읽는다. 없으면 기본값을 쓴다."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path

from . import AppError

DEFAULT_FILE = ".ai-gitgen.json"


@dataclass
class Convention:
    prefixes: list[str] = field(default_factory=lambda: ["feat", "fix", "docs", "refactor", "test", "chore"])
    rules: list[str] = field(default_factory=list)  # AI에게 그대로 전하는 추가 규칙
    checklist: list[str] = field(default_factory=list)  # PR 끝에 붙는 확인 목록
    mask_patterns: list[str] = field(default_factory=list)  # 우리 팀만의 가림 규칙


def load(path: str | None) -> Convention:
    file = Path(path or DEFAULT_FILE)
    if not file.exists():
        if path:
            raise AppError(f"규칙 파일이 없습니다: {path}")
        return Convention()
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as error:
        raise AppError(f"{file}의 JSON 문법이 틀렸습니다: {error}") from None
    if not isinstance(data, dict):
        raise AppError(f"{file}은 {{ }}로 시작해야 합니다.")
    known = {item.name for item in fields(Convention)}
    for key, value in data.items():
        if key not in known:
            raise AppError(f"{file}에 모르는 항목이 있습니다: {key}", f"쓸 수 있는 항목: {', '.join(sorted(known))}")
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            raise AppError(f"{file}의 {key}는 글자 목록이어야 합니다.")
    if data.get("prefixes") == []:
        raise AppError(f"{file}의 prefixes에 하나 이상 적으세요.")
    return Convention(**data)
