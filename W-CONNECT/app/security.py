"""인증·세션·요청 제한·감사로그."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import AuditLog, SessionLocal, SessionRow, User, utcnow

COOKIE = "wc_session"
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z0-9]).{10,128}$")


# ---------- 비밀번호 ----------
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt, _ = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def check_password_policy(password: str) -> None:
    if not PASSWORD_RE.match(password or ""):
        raise HTTPException(422, "비밀번호는 10자 이상이며 영문·숫자·특수문자를 모두 포함해야 합니다")


# ---------- DB 세션 ----------
def get_db():
    with SessionLocal() as db:
        yield db


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


# ---------- 감사로그 (비밀번호·토큰·명함 내용 미기록) ----------
def audit(db: Session, actor: User | None, action: str, target_type: str = "", target_id: str = "",
          result: str = "OK", ip: str = "", detail: str = "") -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, target_type=target_type,
                    target_id=str(target_id or "")[:64], result=result, ip=ip[:64], detail=detail[:300]))


# ---------- 세션 ----------
def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, request: Request) -> str:
    token = secrets.token_urlsafe(32)
    db.add(SessionRow(id=_token_id(token), user_id=user.id, expires_at=utcnow() + timedelta(hours=settings.session_hours),
                      ip=client_ip(request), user_agent=(request.headers.get("user-agent") or "")[:200]))
    return token


def revoke_user_sessions(db: Session, user_id: str) -> int:
    n = 0
    for s in db.scalars(select(SessionRow).where(SessionRow.user_id == user_id, SessionRow.revoked_at.is_(None))):
        s.revoked_at = utcnow()
        n += 1
    return n


def _trusted_proxy(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for net in settings.trusted_proxies:
        try:
            if addr in ipaddress.ip_network(net, strict=False):
                return True
        except ValueError:
            continue
    return False


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    # SSO 연계: 신뢰된 리버스 프록시가 인증 후 전달한 사용자 헤더 (AUTH_MODE=header)
    if settings.auth_mode == "header":
        ip = client_ip(request)
        name = request.headers.get(settings.trusted_header, "")
        if name and _trusted_proxy(ip):
            u = db.scalar(select(User).where(User.username == name))
            if u and u.is_active:
                request.state.user = u
                return u
        raise HTTPException(401, "로그인이 필요합니다")
    token = request.cookies.get(COOKIE, "")
    if not token:
        raise HTTPException(401, "로그인이 필요합니다")
    s = db.get(SessionRow, _token_id(token))
    now = utcnow()
    if (not s or s.revoked_at or s.expires_at < now
            or s.last_seen_at < now - timedelta(minutes=settings.session_idle_minutes)):
        raise HTTPException(401, "세션이 만료되었습니다. 다시 로그인하세요")
    u = db.get(User, s.user_id)
    if not u or not u.is_active:
        raise HTTPException(401, "사용할 수 없는 계정입니다")
    if (now - s.last_seen_at).total_seconds() > 60:
        s.last_seen_at = now
        db.commit()
    request.state.user = u
    request.state.session_id = s.id
    return u


def require_admin(u: User = Depends(current_user)) -> User:
    if u.role != "ADMIN":
        raise HTTPException(403, "관리자 권한이 필요합니다")
    return u


# ---------- 요청 제한 (프로세스 메모리 기반, 단일 인스턴스 기준) ----------
class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self.lock:
            self.hits.clear()


limiter = RateLimiter()

CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def security_headers(response) -> None:
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Content-Security-Policy"] = CSP
    if settings.cookie_secure:
        h["Strict-Transport-Security"] = "max-age=31536000"
