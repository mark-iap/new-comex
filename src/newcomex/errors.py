from __future__ import annotations


class AppError(Exception):
    """Erro de negócio exibido ao operador."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "validation",
        status: int = 400,
        extra: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.extra = extra or {}
