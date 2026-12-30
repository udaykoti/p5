"""Application error hierarchy and global FastAPI JSON exception handlers."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.logging_config import setup_logging

logger = setup_logging("rendergrid.errors")


class AppError(Exception):
    """Base application exception rendered into the standard JSON error envelope."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "app_error",
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class NotFoundError(AppError):
    def __init__(self, message: str, code: str = "not_found") -> None:
        super().__init__(message=message, status_code=404, code=code)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required.", code: str = "unauthorized") -> None:
        super().__init__(message=message, status_code=401, code=code)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Permission denied.", code: str = "forbidden") -> None:
        super().__init__(message=message, status_code=403, code=code)


class ConflictError(AppError):
    def __init__(self, message: str, code: str = "conflict") -> None:
        super().__init__(message=message, status_code=409, code=code)


class ValidationAppError(AppError):
    def __init__(self, message: str, code: str = "validation_error", details: Any = None) -> None:
        super().__init__(message=message, status_code=400, code=code, details=details)


def _error_response(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details,
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers to the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        details = None if isinstance(exc.detail, str) else exc.detail
        return _error_response(exc.status_code, f"http_{exc.status_code}", message, details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        cleaned_errors = [
            {
                "loc": [str(part) for part in err.get("loc", [])],
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return _error_response(
            422,
            "request_validation_error",
            "Request validation failed.",
            cleaned_errors,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return _error_response(
            500,
            "internal_server_error",
            "An unexpected internal server error occurred.",
        )
