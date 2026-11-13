"""Error envelope: {"error": {"code", "message", "details"}} for every API error."""

from __future__ import annotations

import logging
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware import Middleware
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("helios.api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details or {}


def envelope(status: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"error": {"code": code, "message": message, "details": details or {}}})


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, e: ApiError) -> JSONResponse:
        return envelope(e.status, e.code, e.message, e.details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException) -> JSONResponse:
        code = "NOT_FOUND" if e.status_code == 404 else f"HTTP_{e.status_code}"
        return envelope(e.status_code, code, str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError) -> JSONResponse:
        return envelope(422, "VALIDATION", "request does not match the contract",
                        {"errors": e.errors()})

    @app.exception_handler(psycopg.OperationalError)
    async def _db_down(conn: HTTPConnection, e: psycopg.OperationalError) -> JSONResponse:
        """The target database is unreachable, timed out or busy. No driver text: it can name hosts."""
        if conn.scope["type"] != "http":
            raise e
        return envelope(503, "DB_DOWN", db_down_message(e), {"type": type(e).__name__})

    @app.exception_handler(Exception)
    async def _internal(conn: HTTPConnection, e: Exception) -> JSONResponse:
        """Backstop for errors raised outside the routes (in middleware)."""
        return internal_error(conn, e)

    # Route errors are caught one layer further in, inside CORSMiddleware, so a browser on
    # another origin can read the envelope (Starlette runs an Exception handler outside every
    # user middleware). Appended last = innermost; the stack is built on the first request.
    app.user_middleware.append(Middleware(CatchAll))


def internal_error(conn: HTTPConnection, e: BaseException) -> JSONResponse:
    """Anything unexpected: logged with its traceback, reported without one (or any secret)."""
    log.error("unhandled %s on %s %s", type(e).__name__, conn.scope.get("method"), conn.url.path, exc_info=e)
    return envelope(500, "INTERNAL", "internal error; the details are in the server log",
                    {"type": type(e).__name__})


class CatchAll:
    """ASGI middleware: an unhandled exception in an HTTP route becomes a 500 INTERNAL envelope."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as e:
            if started:          # half a response is out; nothing sane to add
                raise
            await internal_error(HTTPConnection(scope), e)(scope, receive, send)


def db_down_message(e: psycopg.OperationalError) -> str:
    if isinstance(e, psycopg.errors.QueryCanceled):
        return "target database timed out; try again"
    if isinstance(e, psycopg.errors.LockNotAvailable):
        return "target database is busy (a table is locked); try again"
    return "target database unavailable"
