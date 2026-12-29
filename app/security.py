"""Local Starlette authentication, session revocation and request policy."""
from collections import deque
from hashlib import sha256
import logging
import secrets
import threading
from time import time
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from starlette.authentication import AuthCredentials, AuthenticationBackend, SimpleUser
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .accounts import verify
from .config import get_settings
from .db import Access, Account, Audit, Login, SessionLocal

router = APIRouter()
TTL = 8 * 60 * 60
_attempts = deque()
_lock = threading.Lock()
# Never forward parser diagnostics containing uploaded bytes or request fragments.
logging.getLogger("python_multipart.multipart").disabled = True
logging.getLogger("multipart.multipart").disabled = True


def cookie():
    return "mr_demo_session" if get_settings().demo_mode else "mr_local_session"


def digest(token):
    return sha256(token.encode()).hexdigest()


def resolve(token):
    with SessionLocal() as db:
        login = db.get(Login, digest(token))
        if login and login.expires > time() and db.get(Account, login.account_id):
            return login.account_id


class LocalAuthentication(AuthenticationBackend):
    async def authenticate(self, conn):
        token = conn.cookies.get(cookie())
        if token:
            actor = await run_in_threadpool(resolve, token)
            if actor:
                return AuthCredentials(["authenticated"]), SimpleUser(actor)


def actor(request):
    if not request.user.is_authenticated:
        raise HTTPException(401, "Sign in required.")
    return request.user.display_name


def authorize(db, cid, owner=False):
    grant = db.get(Access, (cid, db.info["actor"]))
    if not grant or (owner and not grant.owner):
        raise HTTPException(404, "Resource unavailable.")
    db.info["scope"]["audit_target"] = cid
    return grant


class Credentials(BaseModel):
    username: str = Field(max_length=32)
    password: SecretStr = Field(max_length=256)


@router.post("/auth/login")
def sign_in(data: Credentials, request: Request, response: Response):
    now = int(time())
    with _lock:
        while _attempts and _attempts[0] <= now - 60:
            _attempts.popleft()
        if len(_attempts) >= 12:
            raise HTTPException(429, "Too many attempts. Try again in one minute.")
        _attempts.append(now)
    with SessionLocal.begin() as db:
        user = db.query(Account).filter_by(username=data.username).one_or_none()
        valid = verify(data.password.get_secret_value(), user.password_hash if user else "00"*16 + ":" + "00"*32)
        if not user or not valid:
            raise HTTPException(401, "Invalid sign-in.")
        with _lock:
            if now in _attempts:
                _attempts.remove(now)
        token = secrets.token_urlsafe(32)
        old = digest(request.cookies.get(cookie(), ""))
        db.query(Login).filter((Login.expires <= now) | (Login.digest == old)).delete()
        db.add(Login(digest=digest(token), account_id=user.id, expires=now+TTL))
        request.scope["audit_actor"] = user.id
        response.set_cookie(cookie(), token, httponly=True, samesite="strict", max_age=TTL)
        return {"username": user.username}


@router.get("/auth/me")
def current_account(request: Request):
    with SessionLocal() as db:
        return {"username": db.get(Account, actor(request)).username}


@router.post("/auth/logout")
def sign_out(request: Request, response: Response):
    actor(request)
    with SessionLocal.begin() as db:
        db.query(Login).filter_by(digest=digest(request.cookies[cookie()])).delete()
    response.delete_cookie(cookie(), httponly=True, samesite="strict")
    return {"signed_out": True}


def upload_limit():
    return max(1, min(12, get_settings().max_upload_mb)) * 1024 * 1024


def origins():
    return [url for url in get_settings().cors_origin_list
            if urlsplit(url).hostname in {"localhost", "127.0.0.1"} and url.startswith("http://")]


def record(scope, status):
    endpoint = scope.get("endpoint")
    event = getattr(endpoint, "__name__", "request")
    if event == "health" or scope["path"].startswith("/assets/"):
        return
    with SessionLocal.begin() as db:
        db.add(Audit(actor=scope.get("audit_actor"), target=scope.get("audit_target"),
                     event=scope.get("audit_event", event), status=status))


class RequestPolicy:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        headers = Headers(scope=scope)
        status = 0
        user = scope["user"]
        if user.is_authenticated:
            scope["audit_actor"] = user.display_name

        async def start(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                h = MutableHeaders(scope=message)
                h["Cache-Control"] = "no-store"
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["X-Frame-Options"] = "DENY"
            await send(message)

        async def refuse(code, detail):
            await JSONResponse({"detail": detail}, status_code=code)(scope, receive, start)

        limit = upload_limit()+65536 if path.endswith("/clips") else 1024*1024
        size = 0

        async def limited():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                raise HTTPException(413, "Request too large.")
            return message

        try:
            if not scope.get("client") or scope["client"][0] not in {"127.0.0.1", "::1"}:
                return await refuse(403, "Loopback only.")
            if "origin" in headers and headers["origin"] not in origins():
                return await refuse(403, "Origin refused.")
            if path.startswith(("/consultations", "/clips", "/demo", "/auth/")) and path != "/auth/login" and not user.is_authenticated:
                return await refuse(401, "Sign in required.")
            if method not in {"GET", "HEAD", "OPTIONS"} and headers.get("x-mediscribe") != "1":
                return await refuse(403, "Missing request header.")
            length = headers.get("content-length", "0")
            if not length.isdecimal() or len(length) > 12 or int(length) > limit:
                return await refuse(413, "Request too large.")
            await self.app(scope, limited, start)
        except Exception:
            if not status:
                await refuse(500, "Request failed. Check local service availability.")
        finally:
            await run_in_threadpool(record, scope, status or 500)
