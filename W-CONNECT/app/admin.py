"""관리자 API. 관리자 권한은 사용자·운영 관리에 한정되며 타인의 명함 내용 열람 권한을 포함하지 않는다."""
from __future__ import annotations

import os
import secrets
import shutil
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from . import llm, ocr
from .config import VERSION, settings
from .core import get_setting
from .db import (AuditLog, CardImage, Contact, Department, Notification, OcrJob, RetentionPolicy, SessionRow, SystemSetting,
                 User, iso, utcnow)
from .security import audit, check_password_policy, client_ip, get_db, hash_password, require_admin, revoke_user_sessions

router = APIRouter(prefix="/api/admin")
STARTED = time.time()


def _uview(u: User, deps: dict) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "department_id": u.department_id,
            "department": deps.get(u.department_id, ""), "role": u.role, "is_active": u.is_active,
            "locked": bool(u.locked_until and u.locked_until > utcnow()), "failed_attempts": u.failed_attempts,
            "last_login_at": iso(u.last_login_at), "created_at": iso(u.created_at)}


@router.get("/users")
def users(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    deps = {d.id: d.name for d in db.scalars(select(Department))}
    return [_uview(u, deps) for u in db.scalars(select(User).order_by(User.created_at))]


class UserIn(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,50}$")
    display_name: str = Field(min_length=1, max_length=100)
    department_id: int
    role: str = Field(default="USER", pattern="^(USER|ADMIN)$")
    password: str = Field(max_length=128)


@router.post("/users")
def create_user(body: UserIn, request: Request, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "이미 존재하는 계정입니다")
    if not db.get(Department, body.department_id):
        raise HTTPException(422, "부서를 확인하세요")
    check_password_policy(body.password)
    u = User(username=body.username, display_name=body.display_name, department_id=body.department_id, role=body.role,
             password_hash=hash_password(body.password), must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, a, "ADMIN_USER_CREATE", "user", u.id, ip=client_ip(request))
    db.commit()
    return {"id": u.id}


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    department_id: int | None = None
    role: str | None = Field(default=None, pattern="^(USER|ADMIN)$")
    is_active: bool | None = None


@router.put("/users/{uid}")
def update_user(uid: str, body: UserUpdate, request: Request, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "사용자 없음")
    if uid == a.id and (body.is_active is False or body.role == "USER"):
        raise HTTPException(422, "본인 계정의 관리자 권한 해제·비활성화는 할 수 없습니다")
    changes = []
    if body.display_name:
        u.display_name = body.display_name
        changes.append("이름")
    if body.department_id is not None and body.department_id != u.department_id:
        if not db.get(Department, body.department_id):
            raise HTTPException(422, "부서를 확인하세요")
        u.department_id = body.department_id  # 부서 공유 권한은 조회 시점에 재평가됨
        changes.append("부서")
    if body.role and body.role != u.role:
        u.role = body.role
        changes.append("역할")
    if body.is_active is not None and body.is_active != u.is_active:
        u.is_active = body.is_active
        changes.append("활성" if body.is_active else "비활성")
        if not body.is_active:
            revoke_user_sessions(db, u.id)
    audit(db, a, "ADMIN_USER_UPDATE", "user", u.id, ip=client_ip(request), detail=",".join(changes))
    db.commit()
    return {"ok": True}


@router.post("/users/{uid}/reset-password")
def reset_password(uid: str, request: Request, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "사용자 없음")
    temp = "Wc-" + secrets.token_urlsafe(9) + "7!"
    u.password_hash = hash_password(temp)
    u.must_change_password = True
    u.failed_attempts, u.locked_until = 0, None
    revoke_user_sessions(db, u.id)
    audit(db, a, "ADMIN_PASSWORD_RESET", "user", u.id, ip=client_ip(request))
    db.commit()
    return {"temporary_password": temp, "note": "임시 비밀번호는 지금 한 번만 표시됩니다. 최초 로그인 후 변경해야 합니다"}


@router.post("/users/{uid}/unlock")
def unlock(uid: str, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "사용자 없음")
    u.failed_attempts, u.locked_until = 0, None
    audit(db, a, "ADMIN_UNLOCK", "user", u.id)
    db.commit()
    return {"ok": True}


@router.get("/departments")
def departments(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(User.department_id, func.count()).group_by(User.department_id)).all())
    return [{"id": d.id, "code": d.code, "name": d.name, "active": d.active, "users": counts.get(d.id, 0)}
            for d in db.scalars(select(Department).order_by(Department.id))]


class DeptIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{2,30}$")
    name: str = Field(min_length=1, max_length=100)


@router.post("/departments")
def create_dept(body: DeptIn, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Department).where(Department.code == body.code)):
        raise HTTPException(409, "이미 존재하는 부서 코드입니다")
    d = Department(code=body.code, name=body.name)
    db.add(d)
    db.flush()
    audit(db, a, "ADMIN_DEPT_CREATE", "department", str(d.id))
    db.commit()
    return {"id": d.id}


@router.put("/departments/{did}")
def update_dept(did: int, body: DeptIn, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "부서 없음")
    d.name, d.code = body.name, body.code
    audit(db, a, "ADMIN_DEPT_UPDATE", "department", str(d.id))
    db.commit()
    return {"ok": True}


@router.get("/sessions")
def sessions(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    names = {u.id: u.display_name for u in db.scalars(select(User))}
    now = utcnow()
    rows = db.scalars(select(SessionRow).where(SessionRow.revoked_at.is_(None), SessionRow.expires_at > now)
                      .order_by(SessionRow.last_seen_at.desc()).limit(200))
    return [{"id": s.id[:16], "user": names.get(s.user_id, ""), "user_id": s.user_id, "created_at": iso(s.created_at),
             "last_seen_at": iso(s.last_seen_at), "expires_at": iso(s.expires_at), "ip": s.ip, "user_agent": s.user_agent[:80]}
            for s in rows]


@router.post("/sessions/revoke-user/{uid}")
def revoke_sessions(uid: str, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    n = revoke_user_sessions(db, uid)
    audit(db, a, "ADMIN_SESSION_REVOKE", "user", uid, detail=f"{n}개")
    db.commit()
    return {"revoked": n}


def _dir_size(p) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


@router.get("/status")
def status(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    t0 = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        db_state = {"ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "dialect": db.get_bind().dialect.name}
    except Exception as e:  # pragma: no cover
        db_state = {"ok": False, "error": type(e).__name__}
    since = utcnow() - timedelta(days=30)
    ocr_stats = dict(db.execute(select(OcrJob.status, func.count()).where(OcrJob.created_at >= since).group_by(OcrJob.status)).all())
    avg_ms = db.scalar(select(func.avg(OcrJob.duration_ms)).where(OcrJob.status == "DONE", OcrJob.created_at >= since))
    errors = [{"created_at": iso(j.created_at), "engine": j.engine, "error": j.error}
              for j in db.scalars(select(OcrJob).where(OcrJob.status == "FAILED").order_by(OcrJob.created_at.desc()).limit(10))]
    disk = shutil.disk_usage(settings.data_dir)
    return {
        "version": VERSION, "mode": settings.mode, "uptime_s": int(time.time() - STARTED), "database": db_state,
        "ocr": {"engines": ocr.engines_status(), "default": ocr.default_engine(), "jobs_30d": ocr_stats,
                "avg_ms": int(avg_ms or 0), "recent_errors": errors},
        "llm": llm.ping(),
        "storage": {"images_bytes": _dir_size(settings.image_dir), "data_bytes": _dir_size(settings.data_dir),
                    "disk_free_bytes": disk.free, "disk_total_bytes": disk.total},
        "counts": {"users": db.scalar(select(func.count()).select_from(User)),
                   "active_users": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))),
                   "contacts": db.scalar(select(func.count()).select_from(Contact).where(Contact.status == "ACTIVE")),
                   "images": db.scalar(select(func.count()).select_from(CardImage)),
                   "audit_failures_24h": db.scalar(select(func.count()).select_from(AuditLog).where(
                       AuditLog.result != "OK", AuditLog.created_at >= utcnow() - timedelta(days=1)))},
        "auth_mode": settings.auth_mode,
    }


@router.get("/audit")
def audit_logs(action: str = "", actor: str = "", page: int = 1, size: int = 50, a: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    names = {u.id: u.display_name for u in db.scalars(select(User))}
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor:
        stmt = stmt.where(AuditLog.actor_id == actor)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    size = max(1, min(size, 200))
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((max(page, 1) - 1) * size).limit(size))
    actions = sorted(db.scalars(select(AuditLog.action).distinct()))
    return {"total": total, "actions": actions,
            "items": [{"id": r.id, "actor": names.get(r.actor_id or "", "-"), "action": r.action, "target_type": r.target_type,
                       "target_id": r.target_id, "result": r.result, "ip": r.ip, "detail": r.detail,
                       "created_at": iso(r.created_at)} for r in rows]}


class SettingsIn(BaseModel):
    allow_org_share: bool | None = None
    org_name: str | None = Field(default=None, max_length=100)
    brand_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


@router.get("/settings")
def get_settings(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"allow_org_share": get_setting(db, "allow_org_share", "true" if settings.allow_org_share else "false") == "true",
            "org_name": get_setting(db, "org_name", settings.org_name),
            "brand_color": get_setting(db, "brand_color", settings.brand_color),
            "session_hours": settings.session_hours, "session_idle_minutes": settings.session_idle_minutes,
            "max_upload_mb": settings.max_upload_mb, "login_max_failures": settings.login_max_failures,
            "ocr_engine": settings.ocr_engine, "auth_mode": settings.auth_mode}


@router.put("/settings")
def put_settings(body: SettingsIn, request: Request, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    changed = []
    for k, v in body.model_dump(exclude_none=True).items():
        val = ("true" if v else "false") if isinstance(v, bool) else str(v)
        row = db.get(SystemSetting, k)
        if row:
            row.value = val
        else:
            db.add(SystemSetting(key=k, value=val))
        changed.append(k)
    audit(db, a, "ADMIN_SETTINGS", "system", "", ip=client_ip(request), detail=",".join(changed))
    db.commit()
    return {"ok": True}


DEFAULT_RETENTION = {"AUDIT_LOG": 365, "OCR_RAW": 30, "NOTIFICATION": 90}


def ensure_retention(db: Session):
    for k, d in DEFAULT_RETENTION.items():
        if not db.get(RetentionPolicy, k):
            db.add(RetentionPolicy(target=k, days=d))
    db.commit()


@router.get("/retention")
def retention(a: User = Depends(require_admin), db: Session = Depends(get_db)):
    ensure_retention(db)
    return [{"target": r.target, "days": r.days, "enabled": r.enabled, "last_run_at": iso(r.last_run_at)}
            for r in db.scalars(select(RetentionPolicy))]


class RetIn(BaseModel):
    days: int = Field(ge=1, le=3650)
    enabled: bool = True


@router.put("/retention/{target}")
def set_retention(target: str, body: RetIn, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    ensure_retention(db)
    r = db.get(RetentionPolicy, target)
    if not r:
        raise HTTPException(404, "정책 없음")
    r.days, r.enabled = body.days, body.enabled
    audit(db, a, "ADMIN_RETENTION", "policy", target, detail=f"{body.days}일 {body.enabled}")
    db.commit()
    return {"ok": True}


def run_retention(db: Session) -> dict:
    ensure_retention(db)
    out = {}
    now = utcnow()
    for r in db.scalars(select(RetentionPolicy).where(RetentionPolicy.enabled.is_(True))):
        cut = now - timedelta(days=r.days)
        if r.target == "AUDIT_LOG":
            out[r.target] = db.execute(sql_delete(AuditLog).where(AuditLog.created_at < cut)).rowcount
        elif r.target == "OCR_RAW":
            out[r.target] = db.execute(update(OcrJob).where(OcrJob.created_at < cut, OcrJob.raw_text != "")
                                       .values(raw_text="", lines="[]", extracted="{}")).rowcount
        elif r.target == "NOTIFICATION":
            out[r.target] = db.execute(sql_delete(Notification).where(Notification.created_at < cut)).rowcount
        r.last_run_at = now
    db.commit()
    return out


@router.post("/retention/run")
def retention_run(request: Request, a: User = Depends(require_admin), db: Session = Depends(get_db)):
    res = run_retention(db)
    audit(db, a, "ADMIN_RETENTION_RUN", "policy", "", ip=client_ip(request), detail=str(res)[:300])
    db.commit()
    return {"purged": res}


@router.post("/demo/reset")
def demo_reset(request: Request, a: User = Depends(require_admin)):
    if not settings.is_demo:
        raise HTTPException(403, "데모 모드에서만 사용할 수 있습니다")
    from .seed import reset_demo
    reset_demo()
    return {"ok": True, "note": "데모 데이터가 초기화되었습니다. 다시 로그인하세요"}
