from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class AppException(Exception):
    """Base application exception with an HTTP status code."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__(message=message, status_code=status.HTTP_404_NOT_FOUND)


class ConflictError(AppException):
    """Raised when an operation conflicts with existing data (e.g., duplicate email)."""

    def __init__(self, message: str = "Resource conflict") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class ValidationError(AppException):
    """Raised when business validation fails."""

    def __init__(self, message: str = "Validation error") -> None:
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


class GmailAuthError(AppException):
    """Raised when Gmail OAuth configuration or credentials are missing or invalid."""

    def __init__(self, message: str = "Gmail authentication error") -> None:
        super().__init__(message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class GmailAPIError(AppException):
    """Raised when a Gmail API request fails."""

    def __init__(
        self,
        message: str = "Gmail API request failed",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
    ) -> None:
        super().__init__(message=message, status_code=status_code)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""

    @app.exception_handler(AppException)
    async def app_exception_handler(_request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )
