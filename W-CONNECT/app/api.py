"""사용자 API. 모든 권한 검증은 서버에서 수행한다."""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import dedup, imaging, llm, ocr
from .config import VERSION, settings
from .core import (FIELD_LABELS, ViewCtx, apply_share, can_edit, clean_fields, contact_view, get_editable, get_owned,
                   get_visible, new_contact, add_version, org_share_allowed, get_setting, set_tags, share_fields_of,
                   visible_rows, views, filter_fields)
from .db import (CARD_FIELDS, CardImage, CardVersion, ChangeHistory, Contact, ContactTag, Department, DuplicateCandidate,
                 Favorite, Handover, HandoverItem, Interaction, MergeHistory, Notification, OcrJob, Organization, Person,
                 SharePermission, Tag, User, UserPreference, iso, jdump, jload, utcnow)
from .extract import extract
from .search import basic_search, nl_search
from .security import (COOKIE, audit, check_password_policy, client_ip, create_session, current_user, get_db,
                       hash_password, limiter, verify_password)

router = APIRouter(prefix="/api")
METRICS = Counter()


def notify(db: Session, user_id: str, kind: str, message: str, link: str = ""):
    db.add(Notification(user_id=user_id, kind=kind, message=message[:300], link=link))


def prefs_of(db: Session, u: User) -> UserPreference:
    p = db.get(UserPreference, u.id)
    if not p:
        p = UserPreference(user_id=u.id)
        db.add(p)
        db.flush()
    return p


def dept_name(db: Session, dep_id: int) -> str:
    d = db.get(Department, dep_id)
    return d.name if d else ""


# ======================= 인증 =======================
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


@router.get("/public/config")
def public_config(db: Session = Depends(get_db)):
    d = {"brand": settings.brand_name, "org_name": get_setting(db, "org_name", settings.org_name),
         "brand_color": get_setting(db, "brand_color", settings.brand_color), "mode": settings.mode, "version": VERSION,
         "auth_mode": settings.auth_mode}
    if settings.is_demo:
        d["demo_accounts"] = [
            {"username": u.username, "display_name": u.display_name, "department": dept_name(db, u.department_id), "role": u.role}
            for u in db.scalars(select(User).where(User.username.in_(["admin", "ax_a", "ax_b", "other_c"])).order_by(User.username))]
        d["demo_password"] = settings.demo_password
    return d


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not limiter.allow("login:" + ip, settings.login_rate_per_minute):
        raise HTTPException(429, "로그인 시도가 너무 많습니다. 잠시 후 다시 시도하세요")
    u = db.scalar(select(User).where(User.username == body.username.strip()))
    now = utcnow()
    if u and u.locked_until and u.locked_until > now:
        audit(db, u, "LOGIN_LOCKED", "user", u.id, "DENY", ip)
        db.commit()
        raise HTTPException(423, "로그인 실패 횟수 초과로 계정이 잠겼습니다. 잠시 후 다시 시도하거나 관리자에게 문의하세요")
    if not u or not u.password_hash or not verify_password(body.password, u.password_hash):
        if u:
            u.failed_attempts += 1
            if u.failed_attempts >= settings.login_max_failures:
                u.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                u.failed_attempts = 0
        audit(db, u, "LOGIN_FAIL", "user", u.id if u else "", "DENY", ip)
        db.commit()
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다")
    if not u.is_active:
        audit(db, u, "LOGIN_INACTIVE", "user", u.id, "DENY", ip)
        db.commit()
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다")
    u.failed_attempts = 0
    u.locked_until = None
    u.last_login_at = now
    token = create_session(db, u, request)
    audit(db, u, "LOGIN", "user", u.id, "OK", ip)
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict",
                        max_age=settings.session_hours * 3600, path="/")
    return {"ok": True, "must_change_password": u.must_change_password}


@router.post("/auth/logout")
def logout(request: Request, response: Response, u: User = Depends(current_user), db: Session = Depends(get_db)):
    from .db import SessionRow
    sid = getattr(request.state, "session_id", None)
    if sid:
        s = db.get(SessionRow, sid)
        if s:
            s.revoked_at = utcnow()
    audit(db, u, "LOGOUT", "user", u.id, ip=client_ip(request))
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    """로그인 여부만 반환(콘솔 401 오류 없이 초기 화면 결정용)."""
    try:
        current_user(request, db)
        return {"authenticated": True}
    except HTTPException:
        return {"authenticated": False}


@router.get("/auth/me")
def me(u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = prefs_of(db, u)
    db.commit()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == u.id, Notification.read_at.is_(None)))
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "department_id": u.department_id,
            "department": dept_name(db, u.department_id), "role": u.role, "must_change_password": u.must_change_password,
            "preferences": {"theme": p.theme, "view_mode": p.view_mode, "recent_searches": jload(p.recent_searches, []),
                            "onboarded": p.onboarded},
            "unread": unread, "org_share_allowed": org_share_allowed(db), "llm": llm.status(),
            "ocr_engine": ocr.default_engine(), "mode": settings.mode}


class PasswordIn(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)


@router.post("/auth/password")
def change_password(body: PasswordIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current, u.password_hash):
        raise HTTPException(400, "현재 비밀번호가 올바르지 않습니다")
    check_password_policy(body.new)
    u.password_hash = hash_password(body.new)
    u.must_change_password = False
    audit(db, u, "PASSWORD_CHANGE", "user", u.id, ip=client_ip(request))
    db.commit()
    return {"ok": True}


class PrefIn(BaseModel):
    theme: str | None = Field(default=None, pattern="^(light|dark)$")
    view_mode: str | None = Field(default=None, pattern="^(card|list)$")
    onboarded: bool | None = None


@router.put("/preferences")
def set_prefs(body: PrefIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = prefs_of(db, u)
    for k in ("theme", "view_mode", "onboarded"):
        if getattr(body, k) is not None:
            setattr(p, k, getattr(body, k))
    db.commit()
    return {"ok": True}


@router.get("/users")
def list_users(q: str = "", u: User = Depends(current_user), db: Session = Depends(get_db)):
    deps = {d.id: d.name for d in db.scalars(select(Department))}
    stmt = select(User).where(User.is_active.is_(True), User.id != u.id).order_by(User.display_name).limit(200)
    if q:
        stmt = stmt.where((User.display_name.contains(q)) | (User.username.contains(q)))
    return [{"id": x.id, "display_name": x.display_name, "username": x.username, "department": deps.get(x.department_id, "")}
            for x in db.scalars(stmt)]


# ======================= 이미지 · OCR =======================
def _store_image(db: Session, u: User, im, source: str) -> dict:
    orig = imaging.jpeg_bytes(im, 92)
    proc, q = imaging.preprocess(im)
    rec = CardImage(owner_id=u.id, sha256=imaging.sha256(orig), phash=imaging.dhash(proc), width=proc.width,
                    height=proc.height, source=source, quality=jdump(q))
    db.add(rec)
    db.flush()
    (settings.image_dir / f"{rec.id}_orig.jpg").write_bytes(orig)
    proc.save(settings.image_dir / f"{rec.id}.jpg", format="JPEG", quality=90)
    return {"id": rec.id, "width": rec.width, "height": rec.height, "source": source, "quality": q}


@router.post("/images")
async def upload_image(request: Request, file: UploadFile = File(...), u: User = Depends(current_user), db: Session = Depends(get_db)):
    limit = settings.max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"파일은 {settings.max_upload_mb}MB 이하만 등록할 수 있습니다")
    try:
        kind = imaging.sniff(raw, file.filename or "")
        pages = imaging.pdf_pages(raw, settings.max_pdf_pages) if kind == "PDF" else [imaging.decode(raw)]
    except imaging.ImageError as e:
        audit(db, u, "UPLOAD_REJECT", "image", "", "DENY", client_ip(request), str(e))
        db.commit()
        raise HTTPException(422, str(e))
    out = [_store_image(db, u, im, "PDF" if kind == "PDF" else "UPLOAD") for im in pages]
    audit(db, u, "UPLOAD", "image", out[0]["id"], ip=client_ip(request), detail=f"{len(out)}건 {kind}")
    db.commit()
    return {"images": out}


def _image_access(db: Session, u: User, image_id: str) -> CardImage:
    img = db.get(CardImage, image_id)
    if not img:
        raise HTTPException(404, "이미지 없음")
    if img.owner_id == u.id:
        return img
    # 타인 이미지: 내가 조회 가능하고 '원본 이미지' 공유가 허용된 명함의 현재 버전 이미지인 경우만
    for c, v, _ in visible_rows(db, u, (CardVersion.front_image_id == image_id) | (CardVersion.back_image_id == image_id)):
        if share_fields_of(c)["image"]:
            return img
    raise HTTPException(404, "이미지 없음")


@router.get("/images/{image_id}")
def get_image(image_id: str, request: Request, variant: str = "processed", u: User = Depends(current_user), db: Session = Depends(get_db)):
    img = _image_access(db, u, image_id)
    if variant == "original" and img.owner_id != u.id:
        raise HTTPException(404, "이미지 없음")
    path = settings.image_dir / (f"{img.id}_orig.jpg" if variant == "original" else f"{img.id}.jpg")
    if not path.exists():
        raise HTTPException(404, "이미지 파일 없음")
    audit(db, u, "IMAGE_VIEW" if variant != "original" else "IMAGE_DOWNLOAD", "image", img.id, ip=client_ip(request))
    db.commit()
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class TransformIn(BaseModel):
    rotate: int = Field(default=0)
    crop: list[float] | None = Field(default=None, min_length=4, max_length=4)
    auto: bool = True


@router.post("/images/{image_id}/transform")
def transform_image(image_id: str, body: TransformIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    img = db.get(CardImage, image_id)
    if not img or img.owner_id != u.id:
        raise HTTPException(404, "이미지 없음")
    if body.rotate % 90:
        raise HTTPException(422, "회전은 90도 단위입니다")
    from PIL import Image
    with Image.open(settings.image_dir / f"{img.id}_orig.jpg") as src:
        im = src.convert("RGB")
    proc, q = imaging.preprocess(im, auto=body.auto, rotate_deg=body.rotate % 360, crop=body.crop)
    proc.save(settings.image_dir / f"{img.id}.jpg", format="JPEG", quality=90)
    img.width, img.height, img.phash, img.quality = proc.width, proc.height, imaging.dhash(proc), jdump(q)
    audit(db, u, "IMAGE_TRANSFORM", "image", img.id)
    db.commit()
    return {"id": img.id, "width": img.width, "height": img.height, "quality": q, "rev": int(time.time() * 1000)}


@router.get("/ocr/engines")
def ocr_engines(u: User = Depends(current_user)):
    return {"engines": ocr.engines_status(), "default": ocr.default_engine(), "llm": llm.status()}


class OcrIn(BaseModel):
    engine: str | None = Field(default=None, pattern="^(paddle_onnx|tesseract|internal)$")


@router.post("/images/{image_id}/ocr")
def run_ocr(image_id: str, body: OcrIn | None = None, u: User = Depends(current_user), db: Session = Depends(get_db)):
    img = db.get(CardImage, image_id)
    if not img or img.owner_id != u.id:
        raise HTTPException(404, "이미지 없음")
    engine = (body.engine if body else None) or ocr.default_engine()
    if not engine:
        raise HTTPException(503, "사용 가능한 OCR 엔진이 없습니다. 직접 입력으로 등록할 수 있습니다")
    job = OcrJob(user_id=u.id, image_id=img.id, engine=engine)
    db.add(job)
    db.commit()
    t0 = time.perf_counter()
    try:
        engine, lines = ocr.recognize(settings.image_dir / f"{img.id}.jpg", engine)
    except ocr.OcrUnavailable as e:
        job.status, job.error = "FAILED", str(e)[:300]
        db.commit()
        METRICS["ocr_failed"] += 1
        raise HTTPException(503, str(e))
    except Exception as e:
        job.status, job.error = "FAILED", type(e).__name__
        job.duration_ms = int((time.perf_counter() - t0) * 1000)
        db.commit()
        METRICS["ocr_failed"] += 1
        raise HTTPException(502, "OCR 처리에 실패했습니다. 다시 시도하거나 직접 입력하세요")
    fields, evidence = extract(lines)
    text = "\n".join(x["text"] for x in lines)
    llm_fields, llm_state, rejected = llm.structure_card(text)
    for k, v in llm_fields.items():
        if k not in fields or not fields[k]:
            fields[k] = v
            evidence[k] = {"line": None, "source": v, "confidence": None, "method": "llm"}
    job.status = "DONE"
    job.duration_ms = int((time.perf_counter() - t0) * 1000)
    job.raw_text = text
    job.lines = jdump([{k: x.get(k) for k in ("text", "confidence")} for x in lines])
    job.extracted = jdump(fields)
    job.llm_status = llm_state
    METRICS["ocr_done"] += 1
    METRICS["ocr_ms_total"] += job.duration_ms
    audit(db, u, "OCR", "image", img.id, detail=f"{engine} {job.duration_ms}ms")
    db.commit()
    return {"job_id": job.id, "engine": engine, "duration_ms": job.duration_ms,
            "lines": [{k: x.get(k) for k in ("text", "confidence")} for x in lines], "fields": fields,
            "evidence": evidence, "llm_status": llm_state, "llm_rejected": rejected, "review_required": True,
            "confidence_note": None if engine != "tesseract" else "Tesseract는 줄 단위 신뢰도를 제공하지 않아 표시하지 않습니다"}


# ======================= 명함 =======================
class ShareIn(BaseModel):
    visibility: str = "PRIVATE"
    share_reason: str = Field(default="", max_length=1000)
    legal_basis: str = Field(default="", max_length=1000)
    share_fields: dict[str, bool] | None = None
    selected: list[dict] = Field(default_factory=list, max_length=200)


class ContactIn(BaseModel):
    fields: dict[str, str | None]
    tags: list[str] = Field(default_factory=list, max_length=30)
    memo: str = Field(default="", max_length=5000)
    work_memo: str = Field(default="", max_length=5000)
    front_image_id: str | None = None
    back_image_id: str | None = None
    source: str = Field(default="MANUAL", pattern="^(MANUAL|OCR)$")
    decision: str = Field(default="NEW", pattern="^(NEW|SEPARATE|NEW_VERSION|LINK_PERSON)$")
    target_contact_id: str | None = None
    share: ShareIn | None = None


def _check_images(db: Session, u: User, *ids):
    for i in ids:
        if i:
            img = db.get(CardImage, i)
            if not img or img.owner_id != u.id:
                raise HTTPException(404, "이미지 없음")


@router.get("/contacts")
def list_contacts(q: str = "", scope: str = "all", tag: str = "", org_id: int | None = None, visibility: str = "",
                  date_from: str = "", date_to: str = "", sort: str = "updated", page: int = 1, size: int = 24,
                  u: User = Depends(current_user), db: Session = Depends(get_db)):
    res = basic_search(db, u, q[:200], scope, tag[:30], org_id, visibility, date_from[:10], date_to[:10], sort, page, size)
    if q.strip():
        p = prefs_of(db, u)
        rec = [x for x in jload(p.recent_searches, []) if x != q.strip()]
        p.recent_searches = jdump(([q.strip()[:50]] + rec)[:8])
        audit(db, u, "SEARCH", "contact", "", detail=f"결과 {res['total']}건")
    db.commit()
    return res


@router.post("/contacts")
def create_contact(body: ContactIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    fields = clean_fields(body.fields)
    _check_images(db, u, body.front_image_id, body.back_image_id)
    if body.decision == "NEW_VERSION":
        c, _, _ = get_editable(db, u, body.target_contact_id or "")
        v, changed = add_version(db, u, c, fields, change_type="NEW_CARD", source=body.source,
                                 front=body.front_image_id, back=body.back_image_id, keep_images=not body.front_image_id)
        if body.tags:
            set_tags(db, c, sorted(set(body.tags)))
        audit(db, u, "CARD_NEW_VERSION", "contact", c.id, ip=client_ip(request), detail=f"v{v.version_no} 변경 {len(changed)}개 필드")
        if c.owner_id != u.id:
            notify(db, c.owner_id, "CARD_UPDATED", f"{u.display_name}님이 공유 명함에 새 버전을 등록했습니다", f"#/card/{c.id}")
        c.row_version += 1
        db.commit()
        return {"id": c.id, "version_no": v.version_no, "changed": changed}
    person_id = None
    if body.decision == "LINK_PERSON":
        t, _, _ = get_visible(db, u, body.target_contact_id or "")
        person_id = t.person_id
    c = new_contact(db, u, fields, person_id=person_id, front=body.front_image_id, back=body.back_image_id,
                    source=body.source, memo=body.memo, work_memo=body.work_memo)
    set_tags(db, c, body.tags)
    new_users = []
    if body.share:
        new_users = apply_share(db, u, c, body.share.visibility, body.share.share_reason, body.share.legal_basis,
                                body.share.share_fields, body.share.selected)
    db.flush()
    # 등록 단계 자동 중복 검사 → 미해결 후보는 '중복 검토' 대기열로
    cands = dedup.check(db, u, fields, [body.front_image_id, body.back_image_id], exclude=c.id)
    for cd in cands:
        if cd["owned"] and cd["score"] >= 70:
            db.add(DuplicateCandidate(owner_id=u.id, contact_id=c.id, candidate_id=cd["contact_id"], score=cd["score"],
                                      classification=cd["classification"], reasons=jdump(cd["reasons"]),
                                      status="DISMISSED" if body.decision == "SEPARATE" else "OPEN",
                                      resolved_at=utcnow() if body.decision == "SEPARATE" else None))
    for uid_ in new_users:
        notify(db, uid_, "SHARED", f"{u.display_name}님이 명함을 공유했습니다: {fields['name']}", f"#/card/{c.id}")
    audit(db, u, "CARD_CREATE", "contact", c.id, ip=client_ip(request), detail=body.decision)
    db.commit()
    return {"id": c.id, "version_no": 1, "duplicates_queued": sum(1 for cd in cands if cd["owned"] and cd["score"] >= 70)}


@router.get("/contacts/{cid}")
def contact_detail(cid: str, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        c, v, owner = get_visible(db, u, cid)
    except HTTPException:
        # 권한 없음·없는 ID 모두 같은 404(존재 여부 비노출). 시도 기록은 관리자 감사로그에만 남긴다.
        audit(db, u, "CARD_VIEW", "contact", cid, "DENY", client_ip(request))
        db.commit()
        raise
    ctx = ViewCtx(db, u, [c.id])
    d = contact_view(c, v, owner, u, ctx, detail=True)
    if c.owner_id == u.id:
        d["selected"] = [{"user_id": g.user_id, "can_edit": g.can_edit, "display_name": (db.get(User, g.user_id).display_name)}
                         for g in db.scalars(select(SharePermission).where(SharePermission.contact_id == c.id))]
    d["person_contacts"] = len([1 for x in visible_rows(db, u, Contact.person_id == c.person_id)])
    audit(db, u, "CARD_VIEW", "contact", c.id, ip=client_ip(request))
    db.commit()
    return d


class UpdateIn(BaseModel):
    fields: dict[str, str | None]
    tags: list[str] | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=5000)
    work_memo: str | None = Field(default=None, max_length=5000)
    front_image_id: str | None = None
    back_image_id: str | None = None
    row_version: int


@router.put("/contacts/{cid}")
def update_contact(cid: str, body: UpdateIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, v, _ = get_editable(db, u, cid)
    own = c.owner_id == u.id
    fields = clean_fields(body.fields)
    if not own:  # 편집 권한자는 공유된 필드만 수정 가능, 나머지는 기존 값 유지
        allowed = filter_fields(v.fields(), share_fields_of(c), False)
        fields = {k: (fields[k] if k in allowed else v.fields()[k]) for k in CARD_FIELDS}
    _check_images(db, u, body.front_image_id if body.front_image_id != v.front_image_id else None,
                  body.back_image_id if body.back_image_id != v.back_image_id else None)
    # 낙관적 잠금: row_version이 일치할 때만 원자적으로 증가
    res = db.execute(update(Contact).where(Contact.id == cid, Contact.row_version == body.row_version)
                     .values(row_version=Contact.row_version + 1))
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "다른 사용자가 먼저 수정했습니다. 새로고침 후 다시 시도하세요")
    db.refresh(c)
    front = body.front_image_id if own and body.front_image_id is not None else v.front_image_id
    back = body.back_image_id if own and body.back_image_id is not None else v.back_image_id
    nv, changed = add_version(db, u, c, fields, front=front, back=back, keep_images=False)
    if body.tags is not None and (own or share_fields_of(c)["tags"]):
        set_tags(db, c, body.tags)
    if own:
        if body.memo is not None:
            c.memo = body.memo
        if body.work_memo is not None:
            c.work_memo = body.work_memo
    c.updated_at = utcnow()
    audit(db, u, "CARD_UPDATE", "contact", c.id, ip=client_ip(request), detail=f"변경 {len(changed)}개 필드")
    if not own:
        notify(db, c.owner_id, "CARD_UPDATED", f"{u.display_name}님이 공유 명함을 수정했습니다", f"#/card/{c.id}")
    db.commit()
    return {"id": c.id, "version_no": nv.version_no, "changed": changed, "row_version": c.row_version}


@router.put("/contacts/{cid}/share")
def share_contact(cid: str, body: ShareIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = get_owned(db, u, cid)
    before = c.visibility
    new_users = apply_share(db, u, c, body.visibility, body.share_reason, body.legal_basis, body.share_fields, body.selected)
    c.row_version += 1
    c.updated_at = utcnow()
    v = db.get(CardVersion, c.current_version_id)
    for uid_ in new_users:
        notify(db, uid_, "SHARED", f"{u.display_name}님이 명함을 공유했습니다: {v.name}", f"#/card/{c.id}")
    audit(db, u, "SHARE_REVOKE" if body.visibility == "PRIVATE" and before != "PRIVATE" else "SHARE_CHANGE", "contact", c.id,
          ip=client_ip(request), detail=f"{before}→{body.visibility}")
    db.commit()
    return {"ok": True, "visibility": c.visibility, "row_version": c.row_version}


def _delete_image_files(db: Session, ids: set[str]):
    for i in ids:
        if not i:
            continue
        still = db.scalar(select(func.count()).select_from(CardVersion).where(
            (CardVersion.front_image_id == i) | (CardVersion.back_image_id == i)))
        if still:
            continue
        db.execute(sql_delete(OcrJob).where(OcrJob.image_id == i))
        img = db.get(CardImage, i)
        if img:
            db.delete(img)
        for suffix in ("", "_orig"):
            p = settings.image_dir / f"{i}{suffix}.jpg"
            if p.exists():
                p.unlink()


@router.delete("/contacts/{cid}")
def delete_contact(cid: str, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(Contact).where(Contact.id == cid, Contact.owner_id == u.id))
    if not c:
        raise HTTPException(404, "명함을 찾을 수 없습니다")
    images = set()
    for v in db.scalars(select(CardVersion).where(CardVersion.contact_id == cid)):
        images.update([v.front_image_id, v.back_image_id])
    c.current_version_id = None
    db.flush()
    for model, col in [(ChangeHistory, ChangeHistory.contact_id), (Interaction, Interaction.contact_id),
                       (SharePermission, SharePermission.contact_id), (Favorite, Favorite.contact_id),
                       (ContactTag, ContactTag.contact_id), (HandoverItem, HandoverItem.contact_id)]:
        db.execute(sql_delete(model).where(col == cid))
    db.execute(sql_delete(DuplicateCandidate).where((DuplicateCandidate.contact_id == cid) | (DuplicateCandidate.candidate_id == cid)))
    db.execute(sql_delete(MergeHistory).where((MergeHistory.target_id == cid) | (MergeHistory.source_id == cid)))
    db.execute(sql_delete(CardVersion).where(CardVersion.contact_id == cid))
    person_id = c.person_id
    db.delete(c)
    db.flush()
    _delete_image_files(db, images)
    if not db.scalar(select(func.count()).select_from(Contact).where(Contact.person_id == person_id)):
        p = db.get(Person, person_id)
        if p:
            db.delete(p)
    audit(db, u, "CARD_DELETE", "contact", cid, ip=client_ip(request), detail="이미지 파일 포함 파기")
    db.commit()
    return {"ok": True}


def _version_view(v: CardVersion, c: Contact, u: User, db: Session) -> dict:
    own = c.owner_id == u.id
    sf = share_fields_of(c)
    return {"version_no": v.version_no, "change_type": v.change_type, "source": v.source,
            "fields": filter_fields(v.fields(), sf, own), "created_at": iso(v.created_at),
            "created_by": (db.get(User, v.created_by).display_name if db.get(User, v.created_by) else ""),
            "front_image_id": v.front_image_id if own else None, "back_image_id": v.back_image_id if own else None,
            "current": v.id == c.current_version_id}


@router.get("/contacts/{cid}/versions")
def contact_versions(cid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, _, _ = get_visible(db, u, cid)
    own = c.owner_id == u.id
    sf = share_fields_of(c)
    allowed = set(filter_fields({k: "" for k in CARD_FIELDS}, sf, own))
    vers = [_version_view(v, c, u, db) for v in db.scalars(select(CardVersion).where(CardVersion.contact_id == cid)
                                                            .order_by(CardVersion.version_no.desc()))]
    changes = defaultdict(list)
    for ch in db.scalars(select(ChangeHistory).where(ChangeHistory.contact_id == cid).order_by(ChangeHistory.created_at)):
        if ch.field in allowed or (ch.field == "image" and (own or sf["image"])):
            changes[ch.version_no].append({"field": ch.field, "label": FIELD_LABELS.get(ch.field, "명함 이미지"),
                                           "old": ch.old_value, "new": ch.new_value})
    for x in vers:
        x["changes"] = changes.get(x["version_no"], [])
    return vers


@router.post("/contacts/{cid}/restore/{version_no}")
def restore_version(cid: str, version_no: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, cur, _ = get_editable(db, u, cid)
    if c.owner_id != u.id:
        raise HTTPException(403, "이전 버전 복원은 소유자만 가능합니다")
    old = db.scalar(select(CardVersion).where(CardVersion.contact_id == cid, CardVersion.version_no == version_no))
    if not old:
        raise HTTPException(404, "버전 없음")
    v, changed = add_version(db, u, c, old.fields(), change_type="RESTORE", front=old.front_image_id, back=old.back_image_id,
                             keep_images=False)
    c.row_version += 1
    audit(db, u, "CARD_RESTORE", "contact", cid, detail=f"v{version_no} 복원")
    db.commit()
    return {"ok": True, "version_no": v.version_no, "changed": changed}


class FavIn(BaseModel):
    on: bool


@router.post("/contacts/{cid}/favorite")
def favorite(cid: str, body: FavIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    get_visible(db, u, cid)
    f = db.get(Favorite, (u.id, cid))
    if body.on and not f:
        db.add(Favorite(user_id=u.id, contact_id=cid))
    elif not body.on and f:
        db.delete(f)
    db.commit()
    return {"ok": True, "favorite": body.on}


@router.post("/contacts/{cid}/copy")
def copy_contact(cid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, v, owner = get_visible(db, u, cid)
    if c.owner_id == u.id:
        raise HTTPException(422, "이미 내 명함입니다")
    exists = db.scalar(select(Contact).where(Contact.owner_id == u.id, Contact.source_contact_id == cid, Contact.status == "ACTIVE"))
    if exists:
        raise HTTPException(409, "이미 내 명함함에 추가된 명함입니다")
    shared = filter_fields(v.fields(), share_fields_of(c), False)
    nc = new_contact(db, u, {k: shared.get(k, "") for k in CARD_FIELDS}, person_id=c.person_id, source="COPY",
                     source_contact_id=cid)
    audit(db, u, "CARD_COPY", "contact", nc.id, detail=f"원본 {cid}")
    db.commit()
    return {"id": nc.id}


# ---------- 업무 접촉 이력 ----------
class InteractionIn(BaseModel):
    met_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    place: str = Field(default="", max_length=200)
    kind: str = Field(default="회의", max_length=50)
    project: str = Field(default="", max_length=200)
    content: str = Field(min_length=1, max_length=5000)
    follow_up: str = Field(default="", max_length=2000)
    tags: str = Field(default="", max_length=300)
    visibility: str = Field(default="PRIVATE", pattern="^(PRIVATE|SHARED)$")


def _visible_interactions(db: Session, u: User, c: Contact) -> list[Interaction]:
    stmt = select(Interaction).where(Interaction.contact_id == c.id).order_by(Interaction.met_on.desc(), Interaction.created_at.desc())
    items = list(db.scalars(stmt))
    if c.owner_id == u.id:
        return items
    if not share_fields_of(c)["interactions"]:
        return [i for i in items if i.author_id == u.id]
    return [i for i in items if i.visibility == "SHARED" or i.author_id == u.id]


def _iview(db: Session, i: Interaction, u: User) -> dict:
    a = db.get(User, i.author_id)
    return {"id": i.id, "contact_id": i.contact_id, "met_on": i.met_on, "place": i.place, "kind": i.kind, "project": i.project,
            "content": i.content, "follow_up": i.follow_up, "tags": i.tags, "visibility": i.visibility,
            "author": a.display_name if a else "", "mine": i.author_id == u.id, "created_at": iso(i.created_at)}


@router.get("/contacts/{cid}/interactions")
def list_interactions(cid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, _, _ = get_visible(db, u, cid)
    return [_iview(db, i, u) for i in _visible_interactions(db, u, c)]


@router.post("/contacts/{cid}/interactions")
def add_interaction(cid: str, body: InteractionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c, _, _ = get_visible(db, u, cid)
    if c.owner_id != u.id and not can_edit(db, u, c):
        raise HTTPException(403, "접촉 이력 등록 권한이 없습니다")
    i = Interaction(contact_id=cid, author_id=u.id, **body.model_dump())
    db.add(i)
    audit(db, u, "INTERACTION_ADD", "contact", cid)
    db.commit()
    return _iview(db, i, u)


@router.delete("/interactions/{iid}")
def delete_interaction(iid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    i = db.get(Interaction, iid)
    if not i or i.author_id != u.id:
        raise HTTPException(404, "기록 없음")
    db.delete(i)
    audit(db, u, "INTERACTION_DELETE", "interaction", iid)
    db.commit()
    return {"ok": True}


@router.get("/interactions")
def all_interactions(q: str = "", page: int = 1, size: int = 30, u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u)
    names = {c.id: v.name for c, v, _ in rows}
    out = []
    for c, _, _ in rows:
        for i in _visible_interactions(db, u, c):
            d = _iview(db, i, u)
            d["contact_name"] = names[c.id]
            if not q or q.casefold() in " ".join([d["content"], d["project"], d["place"], d["kind"], d["tags"], d["contact_name"]]).casefold():
                out.append(d)
    out.sort(key=lambda x: (x["met_on"], x["created_at"]), reverse=True)
    return {"total": len(out), "items": out[(page - 1) * size: page * size]}


# ======================= 중복 검토 · 병합 =======================
class DupIn(BaseModel):
    fields: dict[str, str | None]
    image_ids: list[str] = Field(default_factory=list, max_length=4)
    exclude: str | None = None


@router.post("/duplicates/check")
def check_duplicates(body: DupIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    f = {k: (body.fields.get(k) or "") for k in CARD_FIELDS}
    return {"candidates": dedup.check(db, u, f, body.image_ids, body.exclude)}


@router.get("/duplicates")
def dup_queue(status: str = "OPEN", u: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    rows = {c.id: (c, v, o) for c, v, o in visible_rows(db, u, Contact.owner_id == u.id)}
    ctx = ViewCtx(db, u, list(rows))
    for d in db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.owner_id == u.id, DuplicateCandidate.status == status)
                        .order_by(DuplicateCandidate.created_at.desc())):
        if d.contact_id not in rows or d.candidate_id not in rows:
            continue
        a, b = rows[d.contact_id], rows[d.candidate_id]
        fa, fb = a[1].fields(), b[1].fields()
        diffs = [{"field": k, "label": FIELD_LABELS[k], "new": fa[k], "old": fb[k]} for k in CARD_FIELDS if fa[k] != fb[k]]
        out.append({"id": d.id, "score": d.score, "classification": d.classification, "label": dedup.LABELS.get(d.classification, ""),
                    "reasons": jload(d.reasons, []), "new": contact_view(*a, u, ctx), "existing": contact_view(*b, u, ctx),
                    "diffs": diffs, "created_at": iso(d.created_at)})
    return out


@router.post("/duplicates/scan")
def dup_scan(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u, Contact.owner_id == u.id)
    existing = {(d.contact_id, d.candidate_id) for d in db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.owner_id == u.id))}
    added = 0
    for c, v, _ in rows:
        for cd in dedup.check(db, u, v.fields(), [v.front_image_id, v.back_image_id], exclude=c.id):
            if not cd["owned"] or cd["score"] < 70:
                continue
            pair, rev = (c.id, cd["contact_id"]), (cd["contact_id"], c.id)
            if pair in existing or rev in existing:
                continue
            existing.add(pair)
            db.add(DuplicateCandidate(owner_id=u.id, contact_id=c.id, candidate_id=cd["contact_id"], score=cd["score"],
                                      classification=cd["classification"], reasons=jdump(cd["reasons"])))
            added += 1
    db.commit()
    return {"added": added}


@router.post("/duplicates/{did}/dismiss")
def dup_dismiss(did: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.get(DuplicateCandidate, did)
    if not d or d.owner_id != u.id:
        raise HTTPException(404, "후보 없음")
    d.status, d.resolved_at = "DISMISSED", utcnow()
    audit(db, u, "DUP_DISMISS", "duplicate", did)
    db.commit()
    return {"ok": True}


class MergeIn(BaseModel):
    target_id: str
    source_id: str
    fields: dict[str, str | None] | None = None
    candidate_id: str | None = None


@router.post("/merges")
def merge(body: MergeIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.target_id == body.source_id:
        raise HTTPException(422, "같은 명함은 병합할 수 없습니다")
    t, s = get_owned(db, u, body.target_id), get_owned(db, u, body.source_id)
    tv, sv = db.get(CardVersion, t.current_version_id), db.get(CardVersion, s.current_version_id)
    fields = clean_fields(body.fields) if body.fields else {k: (sv.fields()[k] or tv.fields()[k]) for k in CARD_FIELDS}
    moved = [i.id for i in db.scalars(select(Interaction).where(Interaction.contact_id == s.id))]
    s_tags = list(db.scalars(select(ContactTag.tag_id).where(ContactTag.contact_id == s.id)))
    t_tags = set(db.scalars(select(ContactTag.tag_id).where(ContactTag.contact_id == t.id)))
    snap = {"target_version_before": tv.version_no, "target_person": t.person_id, "source_person": s.person_id,
            "moved_interactions": moved, "added_tags": [x for x in s_tags if x not in t_tags],
            "source_visibility": s.visibility}
    nv, changed = add_version(db, u, t, fields, change_type="MERGE", source="MERGE",
                              front=sv.front_image_id or tv.front_image_id, back=sv.back_image_id or tv.back_image_id,
                              keep_images=False)
    snap["target_version_after"] = nv.version_no
    db.execute(update(Interaction).where(Interaction.id.in_(moved)).values(contact_id=t.id)) if moved else None
    for tg in snap["added_tags"]:
        db.add(ContactTag(contact_id=t.id, tag_id=tg))
    s.status, s.merged_into_id = "MERGED", t.id
    old_person = s.person_id
    s.person_id = t.person_id
    snap["source_person_moved"] = old_person != t.person_id
    t.row_version += 1
    m = MergeHistory(user_id=u.id, target_id=t.id, source_id=s.id, snapshot=jdump(snap))
    db.add(m)
    for d in db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.owner_id == u.id, DuplicateCandidate.status == "OPEN",
                                                         ((DuplicateCandidate.contact_id.in_([t.id, s.id])) &
                                                          (DuplicateCandidate.candidate_id.in_([t.id, s.id]))))):
        d.status, d.resolved_at = "MERGED", utcnow()
    audit(db, u, "MERGE", "contact", t.id, ip=client_ip(request), detail=f"source {s.id}")
    db.commit()
    return {"ok": True, "merge_id": m.id, "version_no": nv.version_no, "changed": changed}


@router.get("/merges")
def merges(u: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for m in db.scalars(select(MergeHistory).where(MergeHistory.user_id == u.id).order_by(MergeHistory.created_at.desc()).limit(100)):
        t, s = db.get(Contact, m.target_id), db.get(Contact, m.source_id)
        tn = db.get(CardVersion, t.current_version_id).name if t and t.current_version_id else ""
        sn = db.get(CardVersion, s.current_version_id).name if s and s.current_version_id else ""
        out.append({"id": m.id, "target_id": m.target_id, "source_id": m.source_id, "target_name": tn, "source_name": sn,
                    "created_at": iso(m.created_at), "undone_at": iso(m.undone_at)})
    return out


@router.post("/merges/{mid}/undo")
def undo_merge(mid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    m = db.get(MergeHistory, mid)
    if not m or m.user_id != u.id or m.undone_at:
        raise HTTPException(404, "병합 이력 없음")
    snap = jload(m.snapshot, {})
    t, s = db.get(Contact, m.target_id), db.get(Contact, m.source_id)
    if not t or not s or t.owner_id != u.id or s.owner_id != u.id:
        raise HTTPException(404, "병합 이력 없음")
    before = db.scalar(select(CardVersion).where(CardVersion.contact_id == t.id, CardVersion.version_no == snap["target_version_before"]))
    if before:
        add_version(db, u, t, before.fields(), change_type="MERGE_UNDO", source="MERGE", front=before.front_image_id,
                    back=before.back_image_id, keep_images=False)
    if snap.get("moved_interactions"):
        db.execute(update(Interaction).where(Interaction.id.in_(snap["moved_interactions"])).values(contact_id=s.id))
    for tg in snap.get("added_tags", []):
        db.execute(sql_delete(ContactTag).where(ContactTag.contact_id == t.id, ContactTag.tag_id == tg))
    s.status, s.merged_into_id = "ACTIVE", None
    if snap.get("source_person_moved"):
        s.person_id = snap["source_person"]
    s.updated_at = t.updated_at = utcnow()
    t.row_version += 1
    m.undone_at = utcnow()
    audit(db, u, "MERGE_UNDO", "contact", t.id, detail=f"source {s.id}")
    db.commit()
    return {"ok": True}


# ======================= 인물 · 기관 · 이력 · 태그 =======================
@router.get("/persons")
def persons(q: str = "", u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u)
    vs = views(db, u, rows)
    groups = defaultdict(list)
    for v in vs:
        groups[v["person_id"]].append(v)
    out = []
    for pid, items in groups.items():
        items.sort(key=lambda x: x["updated_at"], reverse=True)
        latest = items[0]["fields"]
        if q and q.casefold() not in " ".join([latest.get("name", ""), latest.get("company", ""), latest.get("name_en", "")]).casefold():
            continue
        orgs = sorted({(i["fields"].get("company") or i["fields"].get("company_en") or "") for i in items} - {""})
        out.append({"person_id": pid, "name": latest.get("name", ""), "company": latest.get("company") or latest.get("company_en", ""),
                    "position": latest.get("position", ""), "contacts": len(items), "organizations": orgs,
                    "owners": sorted({i["owner"]["name"] for i in items}), "updated_at": items[0]["updated_at"]})
    out.sort(key=lambda x: (-x["contacts"], x["name"]))
    return out


@router.get("/persons/{pid}")
def person_detail(pid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u, Contact.person_id == pid)
    if not rows:
        raise HTTPException(404, "인물을 찾을 수 없습니다")
    vs = views(db, u, rows)
    timeline = []
    for c, _, _ in rows:
        for v in db.scalars(select(CardVersion).where(CardVersion.contact_id == c.id)):
            f = filter_fields(v.fields(), share_fields_of(c), c.owner_id == u.id)
            timeline.append({"contact_id": c.id, "version_no": v.version_no, "date": iso(v.created_at), "change_type": v.change_type,
                             "company": f.get("company") or f.get("company_en", ""), "department": f.get("department", ""),
                             "position": f.get("position", ""), "title": f.get("title", "")})
    timeline.sort(key=lambda x: x["date"])
    career, last = [], None
    for t in timeline:
        key = (t["company"], t["department"], t["position"], t["title"])
        if key != last:
            career.append(t)
            last = key
    return {"person_id": pid, "contacts": vs, "career": career}


@router.get("/organizations")
def organizations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    vs = views(db, u, visible_rows(db, u))
    agg = defaultdict(lambda: {"count": 0, "mine": 0, "people": set(), "departments": Counter()})
    names = {o.id: o.name for o in db.scalars(select(Organization))}
    for v in vs:
        oid = v["organization_id"]
        if not oid:
            continue
        a = agg[oid]
        a["count"] += 1
        a["mine"] += int(v["owned"])
        a["people"].add(v["person_id"])
        if v["fields"].get("department"):
            a["departments"][v["fields"]["department"]] += 1
    out = [{"id": k, "name": names.get(k, ""), "count": a["count"], "mine": a["mine"], "people": len(a["people"]),
            "departments": [d for d, _ in a["departments"].most_common(5)]} for k, a in agg.items()]
    out.sort(key=lambda x: (-x["count"], x["name"]))
    return out


@router.get("/history")
def change_history(days: int = 365, page: int = 1, size: int = 50, u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u)
    meta = {c.id: (c, v) for c, v, _ in rows}
    if not meta:
        return {"total": 0, "items": []}
    since = utcnow() - timedelta(days=max(1, min(days, 3650)))
    users = {x.id: x.display_name for x in db.scalars(select(User))}
    out = []
    for ch in db.scalars(select(ChangeHistory).where(ChangeHistory.contact_id.in_(list(meta)), ChangeHistory.created_at >= since)
                         .order_by(ChangeHistory.created_at.desc())):
        c, v = meta[ch.contact_id]
        own = c.owner_id == u.id
        sf = share_fields_of(c)
        allowed = set(filter_fields({k: "" for k in CARD_FIELDS}, sf, own))
        if ch.field not in allowed and not (ch.field == "image" and (own or sf["image"])):
            continue
        out.append({"contact_id": c.id, "name": v.name, "version_no": ch.version_no, "field": ch.field,
                    "label": FIELD_LABELS.get(ch.field, "명함 이미지"), "old": ch.old_value, "new": ch.new_value,
                    "changed_by": users.get(ch.changed_by, ""), "created_at": iso(ch.created_at), "owned": own})
    return {"total": len(out), "items": out[(page - 1) * size: page * size]}


@router.get("/tags")
def tags(u: User = Depends(current_user), db: Session = Depends(get_db)):
    vs = views(db, u, visible_rows(db, u))
    cnt = Counter(t for v in vs for t in v["tags"])
    return [{"name": k, "count": n} for k, n in cnt.most_common()]


@router.get("/search/ai")
def ai_search(q: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if not q.strip():
        raise HTTPException(422, "검색어를 입력하세요")
    res = nl_search(db, u, q.strip()[:300])
    audit(db, u, "AI_SEARCH", "contact", "", detail=f"{res['mode']} 결과 {len(res['results'])}건")
    db.commit()
    return res


# ======================= 대시보드 · 네트워크 =======================
@router.get("/dashboard")
def dashboard(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = visible_rows(db, u)
    vs = views(db, u, rows)
    ids = [v["id"] for v in vs]
    mine = [v for v in vs if v["owned"]]
    since30 = utcnow() - timedelta(days=30)
    changed = 0
    if ids:
        changed = db.scalar(select(func.count(func.distinct(ChangeHistory.contact_id))).where(
            ChangeHistory.contact_id.in_(ids), ChangeHistory.created_at >= since30)) or 0
    dup_open = db.scalar(select(func.count()).select_from(DuplicateCandidate).where(
        DuplicateCandidate.owner_id == u.id, DuplicateCandidate.status == "OPEN")) or 0
    monthly = Counter(v["created_at"][:7] for v in vs)
    now = utcnow()
    months = []
    y, m = now.year, now.month
    for _ in range(12):
        months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    orgs = Counter((v["fields"].get("company") or v["fields"].get("company_en")) for v in vs if v["organization_id"])
    vis = Counter(v["visibility"] for v in vs)
    recent_inter = []
    for c, _, _ in rows:
        for i in _visible_interactions(db, u, c)[:3]:
            d = _iview(db, i, u)
            d["contact_name"] = next(v["fields"]["name"] for v in vs if v["id"] == c.id)
            recent_inter.append(d)
    recent_inter.sort(key=lambda x: x["met_on"], reverse=True)
    return {
        "counts": {"visible": len(vs), "mine": len(mine), "shared": len(vs) - len(mine),
                   "organizations": len({v["organization_id"] for v in vs if v["organization_id"]}),
                   "changed_30d": changed, "duplicates_open": dup_open},
        "recent": sorted(vs, key=lambda x: x["created_at"], reverse=True)[:6],
        "recent_interactions": recent_inter[:6],
        "monthly": [{"month": mo, "count": monthly.get(mo, 0)} for mo in months],
        "by_org": [{"name": k, "count": n} for k, n in orgs.most_common(8)],
        "by_visibility": [{"visibility": k, "count": vis.get(k, 0)} for k in ("PRIVATE", "DEPARTMENT", "ORGANIZATION", "SELECTED")],
    }


@router.get("/network")
def network(u: User = Depends(current_user), db: Session = Depends(get_db)):
    vs = views(db, u, visible_rows(db, u))[:150]
    nodes, edges, seen = [], [], set()

    def node(i, label, kind):
        if i not in seen:
            seen.add(i)
            nodes.append({"id": i, "label": label, "kind": kind})
    for v in vs:
        own_id = "u:" + v["owner"]["id"]
        node(own_id, v["owner"]["name"] + ("(나)" if v["owned"] else ""), "user")
        pid = "p:" + v["person_id"]
        node(pid, v["fields"].get("name", ""), "person")
        edges.append({"from": own_id, "to": pid, "kind": "owns"})
        if v["organization_id"]:
            oid = f"o:{v['organization_id']}"
            node(oid, v["fields"].get("company") or v["fields"].get("company_en", ""), "org")
            edges.append({"from": pid, "to": oid, "kind": "works_at"})
    uniq = {(e["from"], e["to"]): e for e in edges}
    return {"nodes": nodes, "edges": list(uniq.values())}


# ======================= 인수인계 =======================
class HandoverIn(BaseModel):
    to_user_id: str
    purpose: str = Field(min_length=2, max_length=1000)
    handover_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    include_mobile: bool = False
    items: list[dict] = Field(min_length=1, max_length=500)


@router.post("/handovers")
def create_handover(body: HandoverIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    to = db.get(User, body.to_user_id)
    if not to or not to.is_active or to.id == u.id:
        raise HTTPException(422, "인수자를 확인하세요")
    h = Handover(from_user_id=u.id, to_user_id=to.id, purpose=body.purpose, handover_date=body.handover_date,
                 include_mobile=body.include_mobile)
    db.add(h)
    db.flush()
    for it in body.items:
        c = get_owned(db, u, str(it.get("contact_id", "")))
        iids = [str(x) for x in it.get("interaction_ids", [])]
        valid = set(db.scalars(select(Interaction.id).where(Interaction.contact_id == c.id, Interaction.author_id == u.id)))
        if any(x not in valid for x in iids):
            raise HTTPException(422, "본인이 작성한 해당 명함의 접촉 이력만 인계할 수 있습니다")
        db.add(HandoverItem(handover_id=h.id, contact_id=c.id, interaction_ids=jdump(iids)))
    notify(db, to.id, "HANDOVER", f"{u.display_name}님이 업무 인맥 {len(body.items)}건을 인계했습니다", "#/handover")
    audit(db, u, "HANDOVER_CREATE", "handover", h.id, ip=client_ip(request), detail=f"to {to.id} {len(body.items)}건")
    db.commit()
    return {"id": h.id}


def _hview(db: Session, h: Handover, u: User) -> dict:
    items = list(db.scalars(select(HandoverItem).where(HandoverItem.handover_id == h.id)))
    prev = []
    for it in items:
        c = db.get(Contact, it.contact_id)
        v = db.get(CardVersion, c.current_version_id) if c and c.current_version_id else None
        prev.append({"contact_id": it.contact_id, "name": v.name if v else "(삭제됨)", "company": v.company if v else "",
                     "interactions": len(jload(it.interaction_ids, [])), "new_contact_id": it.new_contact_id})
    f, t = db.get(User, h.from_user_id), db.get(User, h.to_user_id)
    return {"id": h.id, "from": f.display_name, "to": t.display_name, "purpose": h.purpose, "handover_date": h.handover_date,
            "include_mobile": h.include_mobile, "status": h.status, "created_at": iso(h.created_at), "decided_at": iso(h.decided_at),
            "items": prev, "direction": "sent" if h.from_user_id == u.id else "received"}


@router.get("/handovers")
def handovers(u: User = Depends(current_user), db: Session = Depends(get_db)):
    hs = db.scalars(select(Handover).where((Handover.from_user_id == u.id) | (Handover.to_user_id == u.id))
                    .order_by(Handover.created_at.desc()))
    return [_hview(db, h, u) for h in hs]


@router.post("/handovers/{hid}/{action}")
def decide_handover(hid: str, action: str, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    h = db.get(Handover, hid)
    if not h or h.to_user_id != u.id or h.status != "PENDING" or action not in ("accept", "reject"):
        raise HTTPException(404, "인수인계 요청 없음")
    giver = db.get(User, h.from_user_id)
    if action == "reject":
        h.status, h.decided_at = "REJECTED", utcnow()
        notify(db, h.from_user_id, "HANDOVER", f"{u.display_name}님이 인수인계를 반려했습니다", "#/handover")
        audit(db, u, "HANDOVER_REJECT", "handover", h.id)
        db.commit()
        return {"ok": True}
    n = 0
    for it in db.scalars(select(HandoverItem).where(HandoverItem.handover_id == h.id)):
        c = db.get(Contact, it.contact_id)
        if not c or c.status != "ACTIVE" or c.owner_id != h.from_user_id:
            continue
        v = db.get(CardVersion, c.current_version_id)
        f = v.fields()
        if not h.include_mobile:
            f["mobile"] = ""
        # 개인 메모는 이전하지 않는다. 업무 메모·태그·선택한 접촉 이력만 인계
        nc = new_contact(db, u, f, person_id=c.person_id, source="HANDOVER", work_memo=c.work_memo, source_contact_id=c.id)
        set_tags(db, nc, list(db.scalars(select(Tag.name).join(ContactTag, ContactTag.tag_id == Tag.id)
                                             .where(ContactTag.contact_id == c.id))))
        for iid in jload(it.interaction_ids, []):
            i = db.get(Interaction, iid)
            if i and i.contact_id == c.id:
                db.add(Interaction(contact_id=nc.id, author_id=i.author_id, met_on=i.met_on, place=i.place, kind=i.kind,
                                   project=i.project, content=i.content, follow_up=i.follow_up,
                                   tags=(i.tags + " 인수인계").strip(), visibility="PRIVATE"))
        it.new_contact_id = nc.id
        n += 1
    h.status, h.decided_at = "ACCEPTED", utcnow()
    notify(db, h.from_user_id, "HANDOVER", f"{u.display_name}님이 인수인계 {n}건을 확인했습니다", "#/handover")
    audit(db, u, "HANDOVER_ACCEPT", "handover", h.id, ip=client_ip(request), detail=f"{n}건 from {giver.id if giver else ''}")
    db.commit()
    return {"ok": True, "created": n}


# ======================= 알림 =======================
@router.get("/notifications")
def notifications(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": n.id, "kind": n.kind, "message": n.message, "link": n.link, "read": bool(n.read_at), "created_at": iso(n.created_at)}
            for n in db.scalars(select(Notification).where(Notification.user_id == u.id).order_by(Notification.created_at.desc()).limit(50))]


@router.post("/notifications/read-all")
def notifications_read(u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == u.id, Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
    return {"ok": True}
