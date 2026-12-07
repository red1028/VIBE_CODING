"""권한 판정·필드 단위 공유 필터·버전관리 등 도메인 핵심 로직.

권한 원칙
- 모든 조회는 visible_clause()로 SQL 단계에서 먼저 제한하고, 응답 직전에 contact_view()로 필드 단위 필터링한다.
- 관리자 역할도 이 규칙의 예외가 아니다(관리자라도 타인 비공개 명함 열람 불가).
- 비공개 명함은 404로 응답하여 존재 여부를 노출하지 않는다.
"""
from __future__ import annotations

import re
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .db import (CARD_FIELDS, CardVersion, ChangeHistory, Contact, ContactTag, Department, Favorite, Organization,
                 Person, SharePermission, SystemSetting, Tag, User, iso, jdump, jload, utcnow)
from .extract import norm_phone

VISIBILITIES = ("PRIVATE", "DEPARTMENT", "ORGANIZATION", "SELECTED")
SHARE_GROUPS = {
    "org": ["company", "company_en", "address", "postal_code", "website"],
    "position": ["department", "position", "title", "expertise"],
    "phone": ["phone", "fax"],
    "mobile": ["mobile"],
    "email": ["email"],
    "image": [], "tags": [], "work_memo": [], "interactions": [],
}
DEFAULT_SHARE = {"org": True, "position": True, "phone": True, "mobile": False, "email": True,
                 "image": False, "tags": True, "work_memo": False, "interactions": False}
FIELD_LABELS = {"name": "이름", "name_en": "영문 이름", "company": "회사·기관", "company_en": "영문 회사명", "department": "부서",
                "position": "직급", "title": "직책", "mobile": "휴대전화", "phone": "사무실 전화", "fax": "팩스", "email": "이메일",
                "website": "홈페이지", "postal_code": "우편번호", "address": "주소", "expertise": "자격·전문분야"}


# ---------- 시스템 정책 ----------
def get_setting(db: Session, key: str, default: str) -> str:
    row = db.get(SystemSetting, key)
    return row.value if row else default


def org_share_allowed(db: Session) -> bool:
    return get_setting(db, "allow_org_share", "true" if settings.allow_org_share else "false") == "true"


# ---------- 정규화 ----------
def norm_name(s: str) -> str:
    return re.sub(r"[\s.\-·]", "", (s or "")).casefold()


def norm_email(s: str) -> str:
    return (s or "").strip().casefold()


ORG_NOISE = re.compile(r"\(주\)|㈜|주식회사|\(사\)|사단법인|\(재\)|재단법인|co\.?,?\s*ltd\.?|inc\.?|corp\.?|corporation|limited|[\s.,()&\-]", re.I)


def norm_org(s: str) -> str:
    return ORG_NOISE.sub("", s or "").casefold()


def upsert_org(db: Session, company: str) -> int | None:
    n = norm_org(company)
    if not n:
        return None
    o = db.scalar(select(Organization).where(Organization.norm_name == n))
    if not o:
        o = Organization(name=company.strip(), norm_name=n)
        db.add(o)
        db.flush()
    return o.id


# ---------- 공유 범위 ----------
def share_fields_of(c: Contact) -> dict:
    sf = dict(DEFAULT_SHARE)
    sf.update({k: bool(v) for k, v in (jload(c.share_fields, {}) or {}).items() if k in DEFAULT_SHARE})
    return sf


def visible_clause(db: Session, u: User):
    peers = select(User.id).where(User.department_id == u.department_id)
    grants = select(SharePermission.contact_id).where(SharePermission.user_id == u.id)
    conds = [
        Contact.owner_id == u.id,
        and_(Contact.visibility == "DEPARTMENT", Contact.owner_id.in_(peers)),
        and_(Contact.visibility != "PRIVATE", Contact.id.in_(grants)),
    ]
    if org_share_allowed(db):
        conds.append(Contact.visibility == "ORGANIZATION")
    return and_(Contact.status == "ACTIVE", or_(*conds))


def visible_rows(db: Session, u: User, *where) -> list[tuple[Contact, CardVersion, User]]:
    stmt = (select(Contact, CardVersion, User)
            .join(CardVersion, CardVersion.id == Contact.current_version_id)
            .join(User, User.id == Contact.owner_id)
            .where(visible_clause(db, u), *where))
    return list(db.execute(stmt).all())


def get_visible(db: Session, u: User, contact_id: str) -> tuple[Contact, CardVersion, User]:
    rows = visible_rows(db, u, Contact.id == contact_id)
    if not rows:
        raise HTTPException(404, "명함을 찾을 수 없습니다")
    return rows[0]


def can_edit(db: Session, u: User, c: Contact) -> bool:
    if c.owner_id == u.id:
        return True
    if c.visibility == "PRIVATE":
        return False
    g = db.scalar(select(SharePermission).where(SharePermission.contact_id == c.id, SharePermission.user_id == u.id))
    return bool(g and g.can_edit)


def get_editable(db: Session, u: User, contact_id: str) -> tuple[Contact, CardVersion, User]:
    c, v, o = get_visible(db, u, contact_id)
    if not can_edit(db, u, c):
        raise HTTPException(403, "수정 권한이 없습니다")
    return c, v, o


def get_owned(db: Session, u: User, contact_id: str) -> Contact:
    c = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.owner_id == u.id, Contact.status == "ACTIVE"))
    if not c:
        raise HTTPException(404, "명함을 찾을 수 없습니다")
    return c


# ---------- 응답 변환 ----------
class ViewCtx:
    """목록 변환 시 태그·즐겨찾기·부서 등을 일괄 조회해 N+1 쿼리를 피한다."""

    def __init__(self, db: Session, u: User, contact_ids: list[str]):
        self.tags = defaultdict(list)
        self.favs = set()
        self.depts = {d.id: d.name for d in db.scalars(select(Department))}
        self.orgs = {}
        self.edit = set()
        if contact_ids:
            for cid, name in db.execute(select(ContactTag.contact_id, Tag.name).join(Tag, Tag.id == ContactTag.tag_id)
                                        .where(ContactTag.contact_id.in_(contact_ids))):
                self.tags[cid].append(name)
            self.favs = set(db.scalars(select(Favorite.contact_id).where(Favorite.user_id == u.id,
                                                                         Favorite.contact_id.in_(contact_ids))))
            self.edit = set(db.scalars(select(SharePermission.contact_id).where(
                SharePermission.user_id == u.id, SharePermission.can_edit.is_(True), SharePermission.contact_id.in_(contact_ids))))


def filter_fields(fields: dict, sf: dict, own: bool) -> dict:
    if own:
        return dict(fields)
    out = {"name": fields.get("name", ""), "name_en": fields.get("name_en", "")}
    for g, keys in SHARE_GROUPS.items():
        if sf.get(g):
            for k in keys:
                out[k] = fields.get(k, "")
    return out


def contact_view(c: Contact, v: CardVersion, owner: User, u: User, ctx: ViewCtx, detail: bool = False) -> dict:
    own = c.owner_id == u.id
    sf = share_fields_of(c)
    d = {
        "id": c.id, "person_id": c.person_id, "owned": own,
        "fields": filter_fields(v.fields(), sf, own),
        "visibility": c.visibility, "share_reason": c.share_reason,
        "owner": {"id": owner.id, "name": owner.display_name, "department": ctx.depts.get(owner.department_id, "")},
        "tags": sorted(ctx.tags.get(c.id, [])) if (own or sf["tags"]) else [],
        "favorite": c.id in ctx.favs,
        "version_no": v.version_no, "row_version": c.row_version,
        "front_image_id": v.front_image_id if (own or sf["image"]) else None,
        "back_image_id": v.back_image_id if (own or sf["image"]) else None,
        "has_image": bool(v.front_image_id) if (own or sf["image"]) else False,
        "organization_id": v.organization_id if (own or sf["org"]) else None,
        "can_edit": own or (c.id in ctx.edit and c.visibility != "PRIVATE"),
        "created_at": iso(c.created_at), "updated_at": iso(c.updated_at),
        "source": v.source,
    }
    if own or sf["work_memo"]:
        d["work_memo"] = c.work_memo
    if own:
        d["memo"] = c.memo
        d["legal_basis"] = c.legal_basis
        d["share_fields"] = sf
    else:
        d["shared_groups"] = [k for k, val in sf.items() if val]
    return d


def views(db: Session, u: User, rows) -> list[dict]:
    ctx = ViewCtx(db, u, [c.id for c, _, _ in rows])
    return [contact_view(c, v, o, u, ctx) for c, v, o in rows]


# ---------- 생성·버전 ----------
def clean_fields(raw: dict) -> dict:
    out = {}
    for k in CARD_FIELDS:
        val = raw.get(k, "")
        if val is None:
            val = ""
        if not isinstance(val, str):
            raise HTTPException(422, f"{FIELD_LABELS.get(k, k)} 형식 오류")
        val = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", val).strip()
        if len(val) > 500:
            raise HTTPException(422, f"{FIELD_LABELS.get(k, k)}가 너무 깁니다")
        out[k] = val
    unknown = set(raw) - set(CARD_FIELDS)
    if unknown:
        raise HTTPException(422, "알 수 없는 필드: " + ", ".join(sorted(unknown)))
    if not out["name"]:
        raise HTTPException(422, "이름은 필수입니다")
    if out["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", out["email"]):
        raise HTTPException(422, "이메일 형식이 올바르지 않습니다")
    return out


def _apply_fields(v: CardVersion, f: dict, db: Session):
    for k in CARD_FIELDS:
        setattr(v, k, f.get(k, ""))
    v.name_norm = norm_name(f.get("name", ""))
    v.mobile_norm = norm_phone(f.get("mobile", ""))
    v.email_norm = norm_email(f.get("email", ""))
    v.organization_id = upsert_org(db, f.get("company") or f.get("company_en") or "")


def new_contact(db: Session, u: User, fields: dict, *, person_id: str | None = None, front: str | None = None,
                back: str | None = None, source: str = "MANUAL", memo: str = "", work_memo: str = "",
                source_contact_id: str | None = None) -> Contact:
    if not person_id:
        p = Person()
        db.add(p)
        db.flush()
        person_id = p.id
    c = Contact(owner_id=u.id, person_id=person_id, memo=memo, work_memo=work_memo, source_contact_id=source_contact_id,
                share_fields=jdump(DEFAULT_SHARE))
    db.add(c)
    db.flush()
    v = CardVersion(contact_id=c.id, version_no=1, change_type="CREATE", source=source, created_by=u.id,
                    front_image_id=front, back_image_id=back)
    _apply_fields(v, fields, db)
    db.add(v)
    db.flush()
    c.current_version_id = v.id
    return c


def add_version(db: Session, u: User, c: Contact, fields: dict, *, change_type: str = "UPDATE", source: str = "MANUAL",
                front: str | None = None, back: str | None = None, keep_images: bool = True) -> tuple[CardVersion, list[str]]:
    cur = db.get(CardVersion, c.current_version_id)
    old = cur.fields() if cur else {}
    if keep_images and cur:
        front = front or cur.front_image_id
        back = back or cur.back_image_id
    changed = [k for k in CARD_FIELDS if (old.get(k) or "") != (fields.get(k) or "")]
    img_changed = cur is None or front != cur.front_image_id or back != cur.back_image_id
    if not changed and not img_changed:
        return cur, []
    no = (cur.version_no if cur else 0) + 1
    v = CardVersion(contact_id=c.id, version_no=no, change_type=change_type, source=source, created_by=u.id,
                    front_image_id=front, back_image_id=back)
    _apply_fields(v, fields, db)
    db.add(v)
    db.flush()
    for k in changed:
        db.add(ChangeHistory(contact_id=c.id, version_no=no, field=k, old_value=old.get(k, ""), new_value=fields.get(k, ""),
                             changed_by=u.id))
    if img_changed and cur is not None:
        db.add(ChangeHistory(contact_id=c.id, version_no=no, field="image", old_value="이전 이미지", new_value="새 명함 이미지",
                             changed_by=u.id))
    c.current_version_id = v.id
    c.updated_at = utcnow()
    return v, changed


def set_tags(db: Session, c: Contact, names: list[str]):
    clean = []
    for n in names[:30]:
        n = re.sub(r"\s+", " ", str(n)).strip().lstrip("#")[:30]
        if n and n not in clean:
            clean.append(n)
    for ct in db.scalars(select(ContactTag).where(ContactTag.contact_id == c.id)):
        db.delete(ct)
    db.flush()
    for n in clean:
        t = db.scalar(select(Tag).where(Tag.name == n))
        if not t:
            t = Tag(name=n)
            db.add(t)
            db.flush()
        db.add(ContactTag(contact_id=c.id, tag_id=t.id))


def apply_share(db: Session, u: User, c: Contact, visibility: str, reason: str, legal_basis: str, share_fields: dict | None,
                selected: list[dict]) -> list[str]:
    """반환: 새로 공유받은 사용자 id 목록(알림용)"""
    if visibility not in VISIBILITIES:
        raise HTTPException(422, "공유 범위 값 오류")
    if visibility != "PRIVATE" and not (reason or "").strip():
        raise HTTPException(422, "공유 시 공유 목적을 입력해야 합니다")
    if visibility == "ORGANIZATION" and not org_share_allowed(db):
        raise HTTPException(403, "전사 공유는 기관 정책상 허용되지 않았습니다(관리자 설정)")
    if visibility == "SELECTED" and not selected:
        raise HTTPException(422, "지정 공유 대상 사용자를 선택하세요")
    ids = [s.get("user_id") for s in selected]
    if len(set(ids)) != len(ids) or u.id in ids:
        raise HTTPException(422, "공유 대상 사용자 오류")
    if ids:
        n = len(list(db.scalars(select(User.id).where(User.id.in_(ids), User.is_active.is_(True)))))
        if n != len(ids):
            raise HTTPException(422, "존재하지 않거나 비활성화된 사용자가 포함되어 있습니다")
    c.visibility = visibility
    c.share_reason = (reason or "").strip()[:1000] if visibility != "PRIVATE" else ""
    c.legal_basis = (legal_basis or "").strip()[:1000]
    if share_fields is not None:
        sf = dict(DEFAULT_SHARE)
        sf.update({k: bool(v) for k, v in share_fields.items() if k in DEFAULT_SHARE})
        c.share_fields = jdump(sf)
    before = set(db.scalars(select(SharePermission.user_id).where(SharePermission.contact_id == c.id)))
    for g in db.scalars(select(SharePermission).where(SharePermission.contact_id == c.id)):
        db.delete(g)
    db.flush()
    if visibility == "PRIVATE":
        return []
    for s in selected:
        db.add(SharePermission(contact_id=c.id, user_id=s["user_id"], can_edit=bool(s.get("can_edit")), granted_by=u.id))
    return [i for i in ids if i not in before]


def false_clause():
    return false()
