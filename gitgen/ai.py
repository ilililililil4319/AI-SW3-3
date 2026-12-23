"""Gemini REST API를 한 번 호출한다. 표준 라이브러리만 사용."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from . import AppError

BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.1-flash-lite"
TIMEOUT = 60
HINTS = {
    400: "키와 옵션 값(--model, --temperature, --max-tokens)을 확인하세요.",
    401: "API 키가 틀렸거나 폐기되었습니다.",
    403: "이 키에 권한이 없습니다.",
    404: "--model 이름을 확인하세요.",
    429: "호출 한도를 넘었습니다. 잠시 뒤 다시 실행하세요.",
    500: "AI 서비스 쪽 오류입니다. 잠시 뒤 다시 실행하세요.",
    503: "AI 서비스가 붐빕니다. 잠시 뒤 다시 실행하세요.",
}


def read_key() -> str:
    key = os.environ.get("AI_API_KEY", "").strip()
    if not key:
        raise AppError("AI_API_KEY 환경변수가 설정되지 않았습니다.", "read -rsp 'API 키: ' AI_API_KEY 다음에 export AI_API_KEY")
    if not key.isascii() or any(c.isspace() for c in key):
        raise AppError("AI_API_KEY에 한글이나 빈칸이 섞여 있습니다.")
    return key


def build_payload(system: str, user: str, schema: dict, temperature: float, max_tokens: int) -> dict:
    return {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }


def generate(key: str, model: str, payload: dict) -> tuple[dict, dict]:
    """(AI가 쓴 내용, 사용량)을 돌려준다."""
    request = urllib.request.Request(
        f"{os.environ.get('AI_API_BASE', BASE)}/models/{model}:generateContent",
        data=json.dumps(payload).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json", "User-Agent": "ai-gitgen/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        with error:
            detail = _error_message(error.read().decode("utf-8", "replace"))
        raise AppError(f"AI API 오류 {error.code}: {detail}".replace(key, "[API 키 가림]"), HINTS.get(error.code, "")) from None
    except TimeoutError:
        raise AppError(f"{TIMEOUT}초 동안 응답이 없습니다.", "잠시 뒤 다시 실행하세요.") from None
    except OSError as error:
        raise AppError(f"AI API에 연결하지 못했습니다: {getattr(error, 'reason', error)}", "인터넷 연결을 확인하세요.") from None
    return _read_answer(raw)


def _error_message(raw: str) -> str:
    try:
        return json.loads(raw)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return raw[:300].strip() or "(본문 없음)"


def _read_answer(raw: str) -> tuple[dict, dict]:
    try:
        body = json.loads(raw)
        candidate = (body.get("candidates") or [{}])[0]
        reason = candidate.get("finishReason", "")
        text = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", []) if not part.get("thought"))
    except (ValueError, AttributeError, TypeError):
        raise AppError("AI API의 응답을 읽지 못했습니다.") from None
    if reason == "MAX_TOKENS":
        raise AppError("답이 길이 제한에 걸려 중간에 끊겼습니다.", "--max-tokens 값을 늘리세요.")
    if not text:
        blocked = (body.get("promptFeedback") or {}).get("blockReason")
        raise AppError(f"AI가 글을 만들지 않았습니다. (이유: {blocked or reason or '알 수 없음'})")
    try:
        answer = json.loads(text)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise AppError("AI의 답이 약속한 모양(JSON)이 아닙니다.", "다시 실행해 보세요.")
    return answer, body.get("usageMetadata") or {}
