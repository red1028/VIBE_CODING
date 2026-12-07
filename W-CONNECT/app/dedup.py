"""이미지 중복과 동일 인물 여부를 분리 판정한다.

비교 대상은 '사용자가 조회 가능한 명함'뿐이며, 타인 명함은 공유 허용 필드만 비교·표시한다
(비공개 명함의 존재·연락처·이미지는 판정에 사용하지도 노출하지도 않는다).
판정 결과는 '후보'이며 최종 결정은 사용자가 한다.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from .core import FIELD_LABELS, norm_email, norm_name, norm_org, share_fields_of, visible_rows, views
from .db import CARD_FIELDS, CardImage, User
from .extract import norm_phone
from .imaging import phash_distance

LABELS = {
    "EXACT_DUPLICATE": "완전 중복(동일 이미지)",
    "SAME_PERSON_SAME_INFO": "동일 인물 · 동일 정보",
    "SAME_PERSON_CHANGED": "동일 인물 · 정보 변경",
    "AFFILIATION_CHANGED": "동일 인물 · 소속 변경 후보",
    "SIMILAR": "유사 인물",
}


def name_similarity(a: str, b: str) -> float:
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def check(db: Session, u: User, fields: dict, image_ids: list[str] | None = None, exclude: str | None = None) -> list[dict]:
    imgs = [db.get(CardImage, i) for i in (image_ids or []) if i]
    imgs = [i for i in imgs if i and i.owner_id == u.id]
    rows = visible_rows(db, u)
    vs = {d["id"]: d for d in views(db, u, rows)}
    out = []
    n_name, n_mobile, n_email = norm_name(fields.get("name", "")), norm_phone(fields.get("mobile", "")), norm_email(fields.get("email", ""))
    n_phone, n_org = norm_phone(fields.get("phone", "")), norm_org(fields.get("company") or fields.get("company_en") or "")
    for c, v, owner in rows:
        if c.id == exclude:
            continue
        view = vs[c.id]
        old = view["fields"]
        own = c.owner_id == u.id
        sf = share_fields_of(c)
        reasons, score = [], 0
        img_exact = img_similar = False
        if imgs and (own or sf["image"]):
            for vi in (v.front_image_id, v.back_image_id):
                old_img = db.get(CardImage, vi) if vi else None
                if not old_img:
                    continue
                for ni in imgs:
                    if old_img.sha256 == ni.sha256 or old_img.id == ni.id:
                        img_exact = True
                    elif phash_distance(old_img.phash, ni.phash) <= 6:
                        img_similar = True
        if img_exact:
            reasons.append("SHA-256 파일 해시 일치")
        elif img_similar:
            reasons.append("이미지 지각 해시(pHash) 유사")
        name_eq = bool(n_name) and n_name == norm_name(old.get("name", ""))
        if not name_eq and fields.get("name_en") and old.get("name_en"):
            name_eq = norm_name(fields["name_en"]) == norm_name(old["name_en"])
        sim = name_similarity(fields.get("name", ""), old.get("name", ""))
        mobile_eq = bool(n_mobile) and n_mobile == norm_phone(old.get("mobile", ""))
        email_eq = bool(n_email) and n_email == norm_email(old.get("email", ""))
        phone_eq = bool(n_phone) and n_phone == norm_phone(old.get("phone", ""))
        org_old = norm_org(old.get("company") or old.get("company_en") or "")
        org_eq = bool(n_org) and n_org == org_old
        if name_eq:
            reasons.append("이름 일치")
        elif sim >= 0.75:
            reasons.append(f"이름 유사({sim:.0%})")
        if mobile_eq:
            reasons.append("휴대전화(정규화) 일치")
        if email_eq:
            reasons.append("이메일(정규화) 일치")
        if phone_eq:
            reasons.append("사무실 전화 일치")
        if org_eq:
            reasons.append("기관명(정규화) 일치")
        elif n_org and org_old:
            reasons.append("기관명 상이")
        diffs = []
        for k in CARD_FIELDS:
            if k not in old:
                continue  # 공유되지 않은 필드는 비교·표시하지 않음
            nv, ov = (fields.get(k) or "").strip(), (old.get(k) or "").strip()
            if nv and nv != ov:
                diffs.append({"field": k, "label": FIELD_LABELS[k], "old": ov, "new": nv})
        contact_eq = mobile_eq or email_eq
        if img_exact:
            cls, score = "EXACT_DUPLICATE", 100
        elif name_eq and contact_eq:
            if not diffs:
                cls, score = "SAME_PERSON_SAME_INFO", 95
            elif org_eq or not n_org or not org_old:
                cls, score = "SAME_PERSON_CHANGED", 85
            else:
                cls, score = "AFFILIATION_CHANGED", 80
        elif name_eq and org_eq:
            cls, score = ("SAME_PERSON_SAME_INFO", 75) if not diffs else ("SAME_PERSON_CHANGED", 70)
        elif name_eq and (phone_eq or img_similar):
            cls, score = "AFFILIATION_CHANGED" if not org_eq else "SAME_PERSON_CHANGED", 60
        elif contact_eq or img_similar:
            cls, score = "SIMILAR", 50
        elif name_eq or sim >= 0.85:
            cls, score = "SIMILAR", 40
        else:
            continue
        out.append({"contact_id": c.id, "person_id": c.person_id, "owned": own, "can_edit": view["can_edit"],
                    "name": old.get("name", ""), "company": old.get("company", "") or old.get("company_en", ""),
                    "department": old.get("department", ""), "position": old.get("position", ""),
                    "owner_name": view["owner"]["name"], "classification": cls, "label": LABELS[cls], "score": score,
                    "reasons": reasons, "diffs": diffs, "version_no": v.version_no})
    out.sort(key=lambda x: (-x["score"], not x["owned"]))
    return out[:10]
