import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.admin.router import router as admin_router
from app.config import settings
from app.core.exceptions import ApiError, ErrorEnvelope, unavailable
from app.core.logging import setup
from app.core.middleware import RequestContext
from app.db.session import engine
from app.history.router import router as history_router
from app.notifications.router import router as notifications_router
from app.security.go_client import go
from app.security.rate_limiter import redis_client


@asynccontextmanager
async def lifespan(app):
    setup()
    settings()
    yield
    engine().dispose()


app = FastAPI(
    title="BlueRaven Python API",
    version="1.0",
    debug=False,
    lifespan=lifespan,
    responses={status: {"model": ErrorEnvelope} for status in (401, 403, 404, 409, 422, 429, 500, 503)},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings().allowed_origins,
    allow_methods=["GET", "PUT", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition"],
)
app.add_middleware(RequestContext)


def error(request, exc):
    return JSONResponse(
        status_code=exc.status,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": getattr(request.state, "request_id", "unknown"),
            }
        },
        headers=exc.headers,
    )


@app.exception_handler(ApiError)
async def api_error(request: Request, exc: ApiError):
    return error(request, exc)


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    return error(request, ApiError(422, "invalid_input", "Invalid request fields"))


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    logging.getLogger(__name__).warning("database_failure request_id=%s", request.state.request_id)
    return error(request, unavailable())


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logging.getLogger(__name__).error(
        "unexpected_failure request_id=%s", getattr(request.state, "request_id", "unknown")
    )
    response = error(request, ApiError(500, "internal_error", "Internal error"))
    response.headers["X-Request-ID"] = getattr(request.state, "request_id", "unknown")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        with engine().connect() as conn:
            conn.execute(text("SELECT as_of FROM projection_state WHERE singleton")).scalar_one()
        redis_client().ping()
        go().ready()
    except Exception as exc:
        raise unavailable() from exc
    return {"status": "ready", "adapter": settings().go_adapter}


app.include_router(history_router)
app.include_router(admin_router)
app.include_router(notifications_router)
