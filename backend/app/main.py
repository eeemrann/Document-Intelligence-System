import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, cast

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import health
from app.api.v1.documents import router as documents_router
from app.core.config import get_settings
from app.core.errors import http_error_handler, unexpected_error_handler, validation_error_handler
from app.core.logging import configure_logging
from app.db.session import create_local_schema


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    create_local_schema()
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan, docs_url=f"{settings.api_v1_prefix}/docs", redoc_url=f"{settings.api_v1_prefix}/redoc", openapi_url=f"{settings.api_v1_prefix}/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "X-Tenant-ID", "X-User-ID", "X-Request-ID"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        structlog.get_logger().exception("request_failed", request_id=request_id, method=request.method, path=request.url.path)
        raise
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(round((time.perf_counter() - started) * 1000, 2))
    return response


app.add_exception_handler(StarletteHTTPException, cast(Any, http_error_handler))
app.add_exception_handler(RequestValidationError, cast(Any, validation_error_handler))
app.add_exception_handler(Exception, cast(Any, unexpected_error_handler))
app.include_router(health.router, prefix=settings.api_v1_prefix)
app.include_router(documents_router, prefix=settings.api_v1_prefix)
