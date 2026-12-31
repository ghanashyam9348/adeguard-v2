import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError, OperationalError

from adeguard.api.deps import Db, get_analyzer
from adeguard.api.routers import admin, analyses, auth, insights, reports
from adeguard.config import get_settings

log = logging.getLogger("adeguard.request")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not get_settings().models_url:
        get_analyzer()  # load models before taking traffic, and refuse to start without them
    yield


app = FastAPI(
    title="ADEGuard API",
    version="0.2.0",
    description="VAERS reports are unverified and do not show that a vaccine caused an event.",
    lifespan=lifespan,
)
app.add_middleware(GZipMiddleware, minimum_size=1000)
for module in (auth, reports, insights, analyses, admin):
    app.include_router(module.router, prefix="/api")


@app.middleware("http")
async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """One JSON line per request. Query strings are left out: they can hold search terms."""
    request_id, started = uuid.uuid4().hex, time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        log.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "ms": round(1000 * (time.perf_counter() - started), 1),
                }
            )
        )


@app.exception_handler(DataError)
def invalid_value(_: Request, __: Exception) -> JSONResponse:
    """The database rejected a value, such as text that contains a NUL character."""
    return JSONResponse({"detail": "Invalid value"}, 422)


@app.get("/health/live", tags=["health"])
def live() -> dict[str, str]:
    """The process is up. Does not touch dependencies."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready(session: Db) -> dict[str, str]:
    """The process can serve traffic, which requires the database."""
    try:
        session.execute(text("SELECT 1"))
    except OperationalError as exc:
        raise HTTPException(503, "database unavailable") from exc
    return {"status": "ok"}
