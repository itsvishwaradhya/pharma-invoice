"""Centralized HTTP/domain error classes for the backend."""

from http import HTTPStatus


class AppError(Exception):
    """Base structured error mapped directly to a JSON HTTP response."""

    def __init__(
        self,
        message: str,
        status: int = HTTPStatus.BAD_REQUEST,
        code: str = "BAD_REQUEST",
        errors: list[dict] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.errors = errors or []

    def to_dict(self) -> dict:
        payload: dict = {"error": self.message, "code": self.code}
        if self.errors:
            payload["errors"] = self.errors
        return payload


class BadRequestError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message, HTTPStatus.BAD_REQUEST, "BAD_REQUEST")


class ValidationError(AppError):
    def __init__(self, errors: list[dict], message: str | None = None) -> None:
        msg = message or (errors[0]["message"] if errors else "Validation failed.")
        super().__init__(msg, HTTPStatus.BAD_REQUEST, "VALIDATION_ERROR", errors)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found.") -> None:
        super().__init__(message, HTTPStatus.NOT_FOUND, "NOT_FOUND")


class PayloadTooLargeError(AppError):
    def __init__(self, message: str = "Request payload is too large.") -> None:
        super().__init__(message, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "PAYLOAD_TOO_LARGE")


class DatabaseError(AppError):
    def __init__(self, message: str = "A database error occurred.") -> None:
        super().__init__(message, HTTPStatus.INTERNAL_SERVER_ERROR, "DATABASE_ERROR")


class ConfigurationError(AppError):
    def __init__(self, message: str, code: str = "GEMINI_NOT_CONFIGURED") -> None:
        super().__init__(message, HTTPStatus.SERVICE_UNAVAILABLE, code)


class ExternalServiceError(AppError):
    def __init__(self, message: str, code: str = "GEMINI_API_ERROR") -> None:
        super().__init__(message, HTTPStatus.BAD_GATEWAY, code)
