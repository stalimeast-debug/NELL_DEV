"""Unified JSON error envelope and global FastAPI exception handlers."""

from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import DomainError


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Optional[dict[str, Any]] = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return error_response(exc.http_status, exc.code, exc.message, exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(404, "NOT_FOUND", "The requested resource was not found.")
        if exc.status_code == 405:
            return error_response(
                405, "METHOD_NOT_ALLOWED", "This HTTP method is not allowed on this endpoint."
            )
        detail_msg = exc.detail if isinstance(exc.detail, str) else "Request could not be completed."
        return error_response(exc.status_code, f"HTTP_{exc.status_code}", detail_msg)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields: list[dict[str, str]] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            fields.append({"field": loc or "request", "message": str(err.get("msg", "Invalid value"))})
        summary = (
            f"Please check the input for '{fields[0]['field']}': {fields[0]['message']}."
            if fields
            else "Some request values are missing or invalid."
        )
        return error_response(422, "VALIDATION_ERROR", summary, {"fields": fields})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return error_response(
            500,
            "INTERNAL_ERROR",
            "Something went wrong on the server. Please try again.",
        )
