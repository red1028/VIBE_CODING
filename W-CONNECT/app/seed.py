"""DEMO MODE 전용 가상 사용자·부서·명함 데이터. 운영 모드에서는 호출되지 않는다.

모든 인물·기관·연락처는 가상이다(예약 도메인 .example, 010-0000-XXXX).
시연용 샘플 이미지(samples/cards) 속 인물은 '라이브 등록 시연'을 위해 여기 포함하지 않는다.
"""
from __future__ import annotations

import shutil
from datetime import timedelta

from sqlalchemy import select

from .config import settings
from .core import add_version, apply_share, new_contact, set_tags
from .db import Base, CardVersion, ChangeHistory, Contact, Department, Interaction, SessionLocal, User, engine, utcnow
from .security import hash_password

DEPTS = [("AX", "AX추진부"), ("EXT", "대외협력부"), ("MGMT", "경영지원부")]
USERS = [("admin", "시스템관리자", "MGMT", "ADMIN"), ("ax_a", "김하늘", "AX", "USER"),
         ("ax_b", "이도윤", "AX", "USER"), ("other_c", "박서준", "EXT", "USER")]

F = lambda **kw: {k: kw.get(k, "") for k in ["name", "name_en", "company", "company_en", "department", "position", "title",
                                               "mobile", "phone", "fax", "email", "website", "postal_code", "address", "expertise"]}

CARDS = [
    # owner, months_ago, fields, tags, visibility, share_fields override, interactions[(days_ago, kind, project, content, shared)]
    ("ax_a", 10, F(name="정해원", company="미래전력연구원", department="디지털전환연구실", position="책임연구원",
                   mobile="010-0000-5101", phone="042-000-5101", email="haewon.jung@fpri.example",
                   expertise="AI 기반 발전설비 고장예측, 예지정비 모델"),
     ["AI", "예지정비", "공동연구"], "DEPARTMENT", {"interactions": True},
     [(400, "회의", "발전설비 AI 고장예측", "고장예측 모델 공동연구 범위 협의", True),
      (60, "업무협의", "발전설비 AI 고장예측", "센서 데이터 표준화 및 데이터 제공 범위 협의", True)]),
    ("ax_a", 8, F(name="한소희", company="서해해상풍력(주)", department="사업개발팀", position="부장", mobile="010-0000-5102",
                  phone="041-000-5102", email="sohee.han@seohae-wind.example", expertise="해상풍력 단지 개발"),
     ["풍력", "신재생"], "PRIVATE", None, [(120, "현장방문", "해상풍력 협력", "해상풍력 연계 송전 계획 의견 교환", False)]),
    ("ax_a", 6, F(name="Daniel Brooks", name_en="Daniel Brooks", company_en="Bluefield Grid Solutions Inc.",
                  department="Data Platform Division", position="Director", email="daniel.brooks@bluefield-grid.example",
                  expertise="Grid analytics, data platform"),
     ["데이터", "해외협력"], "ORGANIZATION", None, [(200, "화상회의", "전력 데이터 플랫폼", "데이터 플랫폼 아키텍처 사례 공유", True)]),
    ("ax_a", 4, F(name="윤재희", company="한국가상데이터진흥원", department="데이터활용팀", position="선임", mobile="010-0000-5104",
                  phone="02-000-5104", email="jaehee.yoon@kvdata.example", expertise="공공데이터 개방, 데이터 품질"),
     ["데이터"], "SELECTED", None, [(30, "회의", "공공데이터 개방", "발전 데이터 개방 품질 기준 협의", True)]),
    ("ax_b", 9, F(name="강민서", company="그린수소솔루션(주)", department="연구개발본부", position="수석연구원",
                  mobile="010-0000-5201", email="minseo.kang@greenh2.example", expertise="수전해, 연료전지"),
     ["수소", "신재생"], "DEPARTMENT", None, [(90, "세미나", "수소 혼소 발전", "수소 혼소 실증 협력 가능성 논의", False)]),
    ("ax_b", 3, F(name="서지우", company="에코태양광(주)", department="영업팀", position="과장", mobile="010-0000-5202",
                  email="jiwoo.seo@ecosolar.example"), ["태양광"], "PRIVATE", None, []),
    ("other_c", 7, F(name="문태오", company="동해풍력엔지니어링", department="풍력설계팀", position="차장", mobile="010-0000-5301",
                     email="taeo.moon@donghae-wind.example", expertise="풍력 터빈 설계"), ["풍력"], "DEPARTMENT", None, []),
    ("other_c", 5, F(name="배수아", company="미래전력연구원", department="에너지정책연구실", position="선임연구원",
                     phone="042-000-5302", email="sua.bae@fpri.example", expertise="신재생에너지 정책, 탄소중립"),
     ["정책", "신재생"], "ORGANIZATION", {"interactions": True},
     [(45, "회의", "탄소중립 로드맵", "신재생에너지 확대 시나리오 데이터 요청", True)]),
    ("other_c", 2, F(name="임채원", company="한빛스마트그리드협회", department="회원지원팀", position="대리", mobile="010-0000-5303",
                     email="chaewon.lim@hbsg.example"), [], "PRIVATE", None, []),
]


def _wipe_files():
    if settings.image_dir.exists():
        shutil.rmtree(settings.image_dir, ignore_errors=True)
    settings.image_dir.mkdir(parents=True, exist_ok=True)


def seed(db):
    deps = {}
    for code, name in DEPTS:
        d = Department(code=code, name=name)
        db.add(d)
        db.flush()
        deps[code] = d.id
    users = {}
    for username, display, dep, role in USERS:
        u = User(username=username, display_name=display, department_id=deps[dep], role=role,
                 password_hash=hash_password(settings.demo_password))
        db.add(u)
        db.flush()
        users[username] = u
    now = utcnow()
    for owner, months, fields, tags, vis, sf, inters in CARDS:
        u = users[owner]
        c = new_contact(db, u, fields)
        set_tags(db, c, tags)
        sel = [{"user_id": users["other_c"].id, "can_edit": False}] if vis == "SELECTED" else []
        apply_share(db, u, c, vis, "업무 협력 담당자 정보 공유(시연)" if vis != "PRIVATE" else "",
                    "업무 수행을 위한 연락처 공유(시연용 가상 근거)" if vis != "PRIVATE" else "", sf, sel)
        created = now - timedelta(days=30 * months)
        c.created_at = c.updated_at = created
        db.get(CardVersion, c.current_version_id).created_at = created
        for days, kind, project, content, shared in inters:
            db.add(Interaction(contact_id=c.id, author_id=u.id, met_on=(now - timedelta(days=days)).strftime("%Y-%m-%d"),
                               place="본사 회의실" if kind != "화상회의" else "온라인", kind=kind, project=project, content=content,
                               follow_up="후속 자료 공유", visibility="SHARED" if shared else "PRIVATE"))
        if fields["name"] == "윤재희":  # 승진 이력 시연
            nf = dict(fields, position="팀장", title="팀장")
            v, _ = add_version(db, u, c, nf, change_type="UPDATE")
            v.created_at = now - timedelta(days=20)
            for ch in db.scalars(select(ChangeHistory).where(ChangeHistory.contact_id == c.id)):
                ch.created_at = now - timedelta(days=20)
            c.updated_at = now - timedelta(days=20)
    db.commit()


def seed_if_empty():
    if not settings.is_demo:
        return
    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)):
            return
        seed(db)


def reset_demo():
    if not settings.is_demo:
        raise RuntimeError("데모 모드에서만 초기화할 수 있습니다")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    _wipe_files()
    with SessionLocal() as db:
        seed(db)
        from .admin import ensure_retention
        ensure_retention(db)
