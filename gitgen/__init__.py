"""Git 변경 사항으로 커밋 메시지와 PR 초안을 만드는 도구."""


class AppError(Exception):
    """사용자에게 보여 줄 오류. message는 원인, hint는 해결 방법."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint
