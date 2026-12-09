"""业务错误到 HTTP 状态的映射。"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.errors import (
    AccessDeniedError,
    AuthenticationError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
    ServiceError,
)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def handle_service_error(
        request: Request, error: ServiceError
    ) -> JSONResponse:
        statuses = {
            InvalidInputError: 400,
            AuthenticationError: 401,
            AccessDeniedError: 403,
            NotFoundError: 404,
            ConflictError: 409,
        }
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if isinstance(error, AuthenticationError)
            else None
        )
        return JSONResponse(
            status_code=statuses.get(type(error), 500),
            content={"detail": str(error)},
            headers=headers,
        )
