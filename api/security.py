"""Default-deny ASGI boundary, including future routers and sub-applications."""

import os
import sqlite3
from urllib.parse import urlsplit

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.datastructures import MutableHeaders

from core.logging.logger import get_logger
from core.security.store import ABSOLUTE, Denied, security_store

COOKIE = "__Host-kanasu"
PUBLIC = {("GET", "/api/auth/session"), ("POST", "/api/auth/login")}
TERMINATING = {"/api/auth/logout", "/api/auth/password"}
router = APIRouter(prefix="/api/auth")
log = get_logger(__name__)


def origin():
    value = os.getenv("KANASU_ORIGIN", "https://localhost")
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or value != "https://" + parts.netloc
        or "*" in value
    ):
        raise ValueError("KANASU_ORIGIN must be one exact HTTPS origin")
    return value


def error(status, code, message):
    return JSONResponse({"code": code, "message": message}, status_code=status)


def secure_headers(message):
    headers = MutableHeaders(scope=message)
    headers["Cache-Control"] = "private, no-store"
    headers["Pragma"] = "no-cache"
    headers["Referrer-Policy"] = "no-referrer"
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "DENY"
    headers["Cross-Origin-Resource-Policy"] = "same-origin"
    headers["Content-Security-Policy"] = (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    headers["Strict-Transport-Security"] = "max-age=31536000"


class OwnerBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            # No browser socket is currently part of the application.
            await run_in_threadpool(security_store().event, "unauthorized", "socket")
            return await send({"type": "websocket.close", "code": 1008})
        request = Request(scope)
        method, path = request.method, scope["path"]
        public = (method, path) in PUBLIC
        token = request.cookies.get(COOKIE, "")
        started = suppressed = False

        async def secured(message):
            nonlocal started, suppressed
            if message["type"] == "http.response.start":
                secure_headers(message)
                started = True
            await send(message)

        async def guarded(message):
            nonlocal suppressed
            if (
                message["type"] == "http.response.start"
                and not public
                and path not in TERMINATING
            ):
                # A long-running operation can finish after logout. Let it finish,
                # but withhold the response from a no-longer-authorized session.
                if not await run_in_threadpool(store.check, token, required=False):
                    suppressed = True
                    await expired(scope, receive, secured)
            if not suppressed:
                await secured(message)

        expired = error(401, "expired", "Log in again to continue.")
        try:
            store = security_store()
            allowed = origin()
            headers = request.headers
            source = headers.getlist("origin")
            unsafe = method not in ("GET", "HEAD")
            if (
                scope["scheme"] != "https"
                or headers.getlist("host") != [urlsplit(allowed).netloc]
                or (source and source != [allowed])
                or headers.get("sec-fetch-site", "same-origin")
                not in ("same-origin", "none")
                or (
                    unsafe
                    and (source != [allowed] or headers.getlist("x-kanasu") != ["1"])
                )
            ):
                await run_in_threadpool(store.event, "unauthorized", "origin")
                return await error(
                    403, "forbidden", "Secure same-origin access required."
                )(scope, receive, secured)
            if not public:
                request.state.owner = await run_in_threadpool(store.check, token)
                if not request.state.owner:
                    return await expired(scope, receive, secured)
            if path == "/api/market/history/import":
                # Bound the JSON envelope before the framework reads the upload.
                length = headers.get("content-length", "")
                if (
                    not length.isdecimal()
                    or len(length) > 8
                    or int(length) > 4_100_000
                    or "transfer-encoding" in headers
                ):
                    return await error(
                        413, "invalid_request", "Use smaller CSV files with a known size."
                    )(scope, receive, secured)
            if path.startswith("/api/auth/") and scope["query_string"]:
                return await error(
                    400, "invalid_request", "Unexpected query parameters."
                )(scope, receive, secured)
            await self.app(scope, receive, guarded)
        except (OSError, sqlite3.Error):
            log.critical("Security or application storage unavailable")
            if started:
                raise
            await error(503, "unavailable", "Service temporarily unavailable.")(
                scope, receive, secured
            )


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(max_length=128)
    password: SecretStr = Field(max_length=1024)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: SecretStr = Field(max_length=1024)
    password: SecretStr = Field(max_length=1024)
    confirmation: SecretStr = Field(max_length=1024)


def failure(exc):
    response = error(exc.status, exc.code, exc.message)
    if exc.wait:
        response.headers["Retry-After"] = str(exc.wait)
    return response


@router.post("/login")
def login(request: Request, credentials: Credentials, response: Response):
    try:
        token, overview = security_store().login(
            credentials.username,
            credentials.password.get_secret_value(),
            request.cookies.get(COOKIE, ""),
        )
    except Denied as exc:
        return failure(exc)
    response.set_cookie(
        COOKIE,
        token,
        max_age=ABSOLUTE,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    opening(request)
    return overview


def opening(request):
    service = getattr(request.app.state, "activities", None)
    if service:
        service.history.collector.opening()


@router.get("/session")
def session(request: Request):
    owner = security_store().check(request.cookies.get(COOKIE, ""), required=False)
    if owner:
        opening(request)
    return owner or {"authenticated": False}


@router.post("/interaction")
def interaction(request: Request):
    return security_store().check(request.cookies[COOKIE], touch=True)


def clear(response):
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return {"authenticated": False}


@router.post("/logout")
def logout(request: Request, response: Response):
    security_store().logout(request.cookies[COOKIE])
    return clear(response)


@router.post("/password")
def password(request: Request, change: Change, response: Response):
    try:
        security_store().change(
            request.cookies[COOKIE],
            change.current.get_secret_value(),
            change.password.get_secret_value(),
            change.confirmation.get_secret_value(),
        )
    except Denied as exc:
        return failure(exc)
    return clear(response)
