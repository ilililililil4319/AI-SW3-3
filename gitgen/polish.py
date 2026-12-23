"""AI의 답을 규칙에 맞게 다듬는다(후처리). AI를 다시 부르지 않으므로 호출은 항상 1번이다."""
from __future__ import annotations

import re

from . import AppError
from .convention import Convention

COMMIT_GOOD, COMMIT_MAX, PR_MAX = 50, 72, 80
SECTIONS = (("Why", "why"), ("What", "what"), ("How to Test", "how_to_test"))
EMPTY = "(AI가 채우지 못했습니다. 직접 적어 주세요)"


def one_line(value: object) -> str:
    return " ".join(str(value or "").split())


def title(value: object, limit: int, convention: Convention, notes: list[str]) -> str:
    text = one_line(value).strip("`\"'").rstrip(".")
    if not text:
        raise AppError("AI가 제목을 만들지 않았습니다.", "다시 실행해 보세요.")
    if len(text) > limit:
        cut = text[:limit]
        text = (cut if text[limit] == " " else cut.rsplit(" ", 1)[0]).rstrip(" ,")
        notes.append(f"제목이 {limit}자를 넘어 뒤를 잘랐습니다. 뜻이 통하는지 확인하세요.")
    # 종류: feat(범위)!: 처럼 범위가 붙어도 앞의 낱말만 본다.
    kind = re.match(r"([A-Za-z가-힣]+)(?:\([^)]*\))?!?:", text)
    if not kind or kind.group(1) not in convention.prefixes:
        notes.append(f"제목의 종류가 규칙에 없습니다. 쓸 수 있는 종류: {', '.join(convention.prefixes)}")
    return text


def bullets(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    lines = [re.sub(r"^(?:[-*•]\s+)+", "", one_line(item)) for item in items]
    return [line for line in lines if line]


def commit(answer: dict, convention: Convention) -> tuple[str, str, list[str]]:
    notes: list[str] = []
    head = title(answer.get("title"), COMMIT_MAX, convention, notes)
    if len(head) > COMMIT_GOOD:
        notes.append(f"제목이 {len(head)}자입니다. {COMMIT_GOOD}자 이내를 권장합니다.")
    return head, "\n".join(f"- {line}" for line in bullets(answer.get("bullets"))), notes


def pull_request(answer: dict, convention: Convention) -> tuple[str, str, list[str]]:
    notes: list[str] = []
    head = title(answer.get("title"), PR_MAX, convention, notes)
    parts = []
    for name, key in SECTIONS:
        lines = bullets(answer.get(key))
        if not lines:
            lines = [EMPTY]
            notes.append(f"{name}가 비어 있습니다. 직접 적으세요.")
        parts.append(f"## {name}\n" + "\n".join(f"- {line}" for line in lines))
    if convention.checklist:
        parts.append("## Checklist\n" + "\n".join(f"- [ ] {line}" for line in convention.checklist))
    return head, "\n\n".join(parts), notes
