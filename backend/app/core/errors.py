from typing import Any

import structlog
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def problem(status: int, title: str, detail: str, request: Request, errors: Any = None) -> JSONResponse:
    payload: dict[str, Any] = {"type": "about:blank", "title": title, "status": status, "detail": detail, "instance": str(request.url)}
    if errors is not None:
        payload["errors"] = errors
    return JSONResponse(payload, status_code=status, media_type="application/problem+json")


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    response = problem(exc.status_code, "Request failed", str(exc.detail), request)
    for key, value in (exc.headers or {}).items():
        response.headers[key] = value
    return response


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return problem(422, "Validation error", "The request did not satisfy the API contract.", request, exc.errors())


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    structlog.get_logger().exception("unhandled_error", path=request.url.path)
    return problem(500, "Internal server error", "An unexpected error occurred.", request)
