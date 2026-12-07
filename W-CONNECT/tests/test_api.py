"""기능·권한·보안 통합 테스트 (SQLite, 실제 로컬 OCR 포함)."""
import io
import uuid

import pytest
from PIL import Image

from app import ocr

HAS_OCR = ocr.default_engine() is not None


def uniq(prefix="테스트"):
    return prefix + uuid.uuid4().hex[:4]


def mk(c, name=None, **fields):
    body = {"fields": {"name": name or uniq(), **fields}}
    r = c.post("/api/contacts", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def upload(c, data, name="card.png"):
    r = c.post("/api/images", files={"file": (name, data, "application/octet-stream")})
    assert r.status_code == 200, r.text
    return r.json()["images"]


def share(c, cid, vis, selected=None, **sf):
    r = c.put(f"/api/contacts/{cid}/share", json={"visibility": vis, "share_reason": "업무 협의 목적", "legal_basis": "테스트",
                                                   "share_fields": sf or None, "selected": selected or []})
    return r


# ---------------- 인증 ----------------
def test_login_success_and_me(client):
    c = client("ax_a")
    me = c.get("/api/auth/me").json()
    assert me["username"] == "ax_a" and me["department"] == "AX추진부" and me["role"] == "USER"


def test_login_failure_generic_message(client):
    c = client()
    r1 = c.post("/api/auth/login", json={"username": "ax_a", "password": "wrong-password"})
    r2 = c.post("/api/auth/login", json={"username": "no_such_user", "password": "wrong-password"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"]  # 계정 존재 여부 비노출


def test_lockout_after_repeated_failures(client, app):
    a = client("admin")
    uname = "lock_" + uuid.uuid4().hex[:5]
    dep = a.get("/api/admin/departments").json()[0]["id"]
    assert a.post("/api/admin/users", json={"username": uname, "display_name": "잠금", "department_id": dep,
                                            "password": "Lock-test-2026!"}).status_code == 200
    c = client()
    for _ in range(5):
        assert c.post("/api/auth/login", json={"username": uname, "password": "bad"}).status_code == 401
    r = c.post("/api/auth/login", json={"username": uname, "password": "Lock-test-2026!"})
    assert r.status_code == 423  # 올바른 비밀번호여도 잠금 중
    uid = next(u["id"] for u in a.get("/api/admin/users").json() if u["username"] == uname)
    assert a.post(f"/api/admin/users/{uid}/unlock").status_code == 200
    assert c.post("/api/auth/login", json={"username": uname, "password": "Lock-test-2026!"}).status_code == 200


def test_unauthenticated_blocked(client):
    c = client()
    for path in ("/api/contacts", "/api/dashboard", "/api/auth/me", "/api/admin/users"):
        assert c.get(path).status_code == 401


def test_logout_revokes_session(client):
    c = client("ax_b")
    cookie = c.cookies.get("wc_session")
    assert c.post("/api/auth/logout").status_code == 200
    from fastapi.testclient import TestClient
    from tests.conftest import H
    c2 = TestClient(c.app, headers=H, cookies={"wc_session": cookie})
    assert c2.get("/api/auth/me").status_code == 401  # 서버측 세션 폐기 확인


def test_session_idle_expiry(client):
    from datetime import timedelta
    from app.db import SessionLocal, SessionRow, utcnow
    c = client("ax_b")
    with SessionLocal() as db:
        for s in db.query(SessionRow).filter(SessionRow.revoked_at.is_(None)).all():
            s.last_seen_at = utcnow() - timedelta(hours=5)
        db.commit()
    assert c.get("/api/auth/me").status_code == 401


def test_csrf_header_and_origin_required(client):
    c = client("ax_a")
    from fastapi.testclient import TestClient
    raw = TestClient(c.app, cookies=c.cookies)
    assert raw.post("/api/contacts", json={"fields": {"name": "x"}}).status_code == 403
    assert c.post("/api/contacts", json={"fields": {"name": "x"}}, headers={"Origin": "http://evil.example"}).status_code == 403


def test_security_headers(client):
    r = client().get("/")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"


def test_password_change_policy(client):
    c = client("ax_b")
    assert c.post("/api/auth/password", json={"current": "Test-only-pass-2026!", "new": "short"}).status_code == 422


# ---------------- 명함 CRUD · 버전 ----------------
def test_manual_create_update_versions_and_conflict(client):
    c = client("ax_a")
    cid = mk(c, company="가상기관(주)", position="과장", mobile="010-0000-9001")
    d = c.get(f"/api/contacts/{cid}").json()
    assert d["visibility"] == "PRIVATE"  # 기본 비공개
    body = {"fields": {**d["fields"], "position": "차장"}, "row_version": d["row_version"]}
    r = c.put(f"/api/contacts/{cid}", json=body)
    assert r.status_code == 200 and r.json()["changed"] == ["position"]
    assert c.put(f"/api/contacts/{cid}", json=body).status_code == 409  # 동시 수정 충돌
    vers = c.get(f"/api/contacts/{cid}/versions").json()
    assert [v["version_no"] for v in vers] == [2, 1]
    assert vers[0]["changes"][0] == {"field": "position", "label": "직급", "old": "과장", "new": "차장"}
    assert c.post(f"/api/contacts/{cid}/restore/1").status_code == 200
    assert c.get(f"/api/contacts/{cid}").json()["fields"]["position"] == "과장"


def test_validation_errors(client):
    c = client("ax_a")
    assert c.post("/api/contacts", json={"fields": {"name": ""}}).status_code == 422
    assert c.post("/api/contacts", json={"fields": {"name": "a", "email": "not-an-email"}}).status_code == 422
    assert c.post("/api/contacts", json={"fields": {"name": "a", "evil": "x"}}).status_code == 422


def test_delete_removes_files(client, sample):
    from app.config import settings
    c = client("ax_a")
    img = upload(c, sample("12_lowres.png"), "12_lowres.png")[0]
    assert img["quality"]["low_quality"] is True  # 저화질 경고
    r = c.post("/api/contacts", json={"fields": {"name": uniq()}, "front_image_id": img["id"]})
    cid = r.json()["id"]
    assert (settings.image_dir / f"{img['id']}.jpg").exists()
    assert c.delete(f"/api/contacts/{cid}").status_code == 200
    assert not (settings.image_dir / f"{img['id']}.jpg").exists()
    assert not (settings.image_dir / f"{img['id']}_orig.jpg").exists()
    assert c.get(f"/api/contacts/{cid}").status_code == 404


# ---------------- 업로드 보안 ----------------
def test_upload_rejects_forged_and_mismatched(client):
    c = client("ax_a")
    r = c.post("/api/images", files={"file": ("x.png", b"<script>alert(1)</script>", "image/png")})
    assert r.status_code == 422
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, "PNG")
    r = c.post("/api/images", files={"file": ("x.jpg", buf.getvalue(), "image/jpeg")})  # 확장자 위조
    assert r.status_code == 422
    r = c.post("/api/images", files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100, "image/png")})  # 손상
    assert r.status_code == 422


def test_upload_size_limit(client):
    c = client("ax_a")
    r = c.post("/api/images", files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * (13 * 1024 * 1024), "image/png")})
    assert r.status_code == 413


def test_decompression_bomb_rejected(client):
    c = client("ax_a")
    buf = io.BytesIO()
    Image.new("1", (8000, 6000)).save(buf, "PNG")  # 4,800만 픽셀
    r = c.post("/api/images", files={"file": ("bomb.png", buf.getvalue(), "image/png")})
    assert r.status_code == 422


def test_path_traversal_image_id(client):
    c = client("ax_a")
    assert c.get("/api/images/..%2F..%2Fwconnect.db").status_code == 404
    assert c.get("/api/images/../../app/config.py").status_code in (404, 405)


def test_pdf_multipage(client, sample):
    c = client("ax_a")
    imgs = upload(c, sample("15_scan_two_pages.pdf"), "scan.pdf")
    assert len(imgs) == 2 and all(i["source"] == "PDF" for i in imgs)


def test_tilted_card_boundary_detection(client, sample):
    c = client("ax_a")
    img = upload(c, sample("11_tilted.png"), "11_tilted.png")[0]
    assert any("경계 검출" in s for s in img["quality"]["steps"])
    assert img["width"] < 1500  # 배경이 잘려 나감
    r = c.post(f"/api/images/{img['id']}/transform", json={"rotate": 90, "auto": False})
    assert r.status_code == 200 and r.json()["height"] > r.json()["width"]


# ---------------- OCR ----------------
@pytest.mark.skipif(not HAS_OCR, reason="로컬 OCR 모델 없음")
def test_real_ocr_korean_card(client, sample):
    c = client("ax_a")
    img = upload(c, sample("01_kr_basic.png"), "01.png")[0]
    r = c.post(f"/api/images/{img['id']}/ocr", json={})
    assert r.status_code == 200, r.text
    j = r.json()
    f = j["fields"]
    assert f["name"] == "김민준"
    assert f["email"] == "minjun.kim@hanbit-energy.example"
    assert f["mobile"].replace(" ", "") == "010-0000-1234"
    assert f["company"] == "한빛에너지기술(주)"
    assert all(isinstance(x["confidence"], float) for x in j["lines"])  # 엔진이 제공한 실제 신뢰도
    assert j["evidence"]["name"]["source"] and j["llm_status"] == "NOT_CONFIGURED"


def test_ocr_other_users_image_blocked(client, sample):
    a = client("ax_a")
    img = upload(a, sample("02_en_basic.png"), "02.png")[0]
    b = client("ax_b")
    assert b.post(f"/api/images/{img['id']}/ocr", json={}).status_code == 404
    assert b.get(f"/api/images/{img['id']}").status_code == 404


# ---------------- 중복 · 동일 인물 ----------------
def test_exact_duplicate_by_file_hash(client, sample):
    c = client("ax_b")
    i1 = upload(c, sample("13_double_front.png"))[0]
    r = c.post("/api/contacts", json={"fields": {"name": "송지아", "company": "미래에너지재단", "mobile": "010-0000-1313"},
                                      "front_image_id": i1["id"]})
    first = r.json()["id"]
    i2 = upload(c, sample("13_double_front.png"))[0]
    cands = c.post("/api/duplicates/check", json={"fields": {"name": "송지아"}, "image_ids": [i2["id"]]}).json()["candidates"]
    top = cands[0]
    assert top["contact_id"] == first and top["classification"] == "EXACT_DUPLICATE"
    assert "SHA-256 파일 해시 일치" in top["reasons"]


def test_same_person_changed_and_new_version(client):
    c = client("ax_b")
    old = {"name": "박지훈", "company": "그린수소솔루션(주)", "department": "사업개발팀", "position": "과장",
           "mobile": "010-0000-4004", "email": "jihoon.park@greenh2.example"}
    cid = c.post("/api/contacts", json={"fields": old}).json()["id"]
    new = dict(old, department="전략기획실", position="차장")
    cands = c.post("/api/duplicates/check", json={"fields": new}).json()["candidates"]
    top = next(x for x in cands if x["contact_id"] == cid)
    assert top["classification"] == "SAME_PERSON_CHANGED"
    assert {d["field"] for d in top["diffs"]} == {"department", "position"}
    r = c.post("/api/contacts", json={"fields": new, "decision": "NEW_VERSION", "target_contact_id": cid})
    assert r.status_code == 200 and r.json()["version_no"] == 2
    hist = c.get("/api/history").json()["items"]
    assert any(h["contact_id"] == cid and h["field"] == "position" and h["old"] == "과장" for h in hist)


def test_affiliation_change_and_similar_person(client):
    c = client("ax_b")
    cid = c.post("/api/contacts", json={"fields": {"name": "최유나", "company": "한빛스마트그리드협회", "mobile": "010-0000-8008"}}).json()["id"]
    moved = {"name": "최유나", "company": "서해해상풍력(주)", "mobile": "010-0000-8008"}
    top = next(x for x in c.post("/api/duplicates/check", json={"fields": moved}).json()["candidates"] if x["contact_id"] == cid)
    assert top["classification"] == "AFFILIATION_CHANGED"
    other = {"name": "최유나", "company": "전혀다른기관", "mobile": "010-0000-9999"}
    top2 = next(x for x in c.post("/api/duplicates/check", json={"fields": other}).json()["candidates"] if x["contact_id"] == cid)
    assert top2["classification"] == "SIMILAR"  # 동명이인은 동일 인물로 확정하지 않음


def test_duplicate_check_never_reveals_private_cards(client):
    a = client("ax_a")
    secret = {"name": "비공개인물", "mobile": "010-0000-7777", "email": "secret@private.example"}
    a.post("/api/contacts", json={"fields": secret})
    b = client("ax_b")
    assert b.post("/api/duplicates/check", json={"fields": secret}).json()["candidates"] == []


def test_merge_and_undo(client):
    c = client("ax_b")
    f = {"name": "병합대상", "company": "병합기관", "mobile": "010-0000-6060"}
    t = c.post("/api/contacts", json={"fields": f}).json()["id"]
    s = c.post("/api/contacts", json={"fields": dict(f, position="부장")}).json()["id"]
    c.post(f"/api/contacts/{s}/interactions", json={"met_on": "2026-01-02", "content": "병합 전 기록"})
    queue = c.get("/api/duplicates").json()
    assert any({q["new"]["id"], q["existing"]["id"]} == {t, s} for q in queue)
    m = c.post("/api/merges", json={"target_id": t, "source_id": s}).json()
    assert c.get(f"/api/contacts/{s}").status_code == 404
    assert c.get(f"/api/contacts/{t}").json()["fields"]["position"] == "부장"
    assert len(c.get(f"/api/contacts/{t}/interactions").json()) == 1
    assert c.post(f"/api/merges/{m['merge_id']}/undo").status_code == 200
    assert c.get(f"/api/contacts/{s}").status_code == 200
    assert c.get(f"/api/contacts/{t}").json()["fields"]["position"] == ""
    assert len(c.get(f"/api/contacts/{s}/interactions").json()) == 1


# ---------------- 공유 · 접근권한 ----------------
def test_department_share_and_field_filtering(client, sample):
    a = client("ax_a")
    img = upload(a, sample("03_mixed.png"))[0]
    cid = a.post("/api/contacts", json={"fields": {"name": "부서공유인물", "company": "가상기관", "mobile": "010-0000-1001",
                                                   "email": "dept@share.example"}, "memo": "개인메모-비밀",
                                        "work_memo": "업무메모", "front_image_id": img["id"]}).json()["id"]
    b, c = client("ax_b"), client("other_c")
    assert b.get(f"/api/contacts/{cid}").status_code == 404  # 공유 전
    assert share(a, cid, "DEPARTMENT").status_code == 200
    d = b.get(f"/api/contacts/{cid}").json()
    assert d["fields"]["email"] == "dept@share.example"
    assert "mobile" not in d["fields"] and "memo" not in d and "work_memo" not in d  # 휴대전화·메모 기본 비공개
    assert d["front_image_id"] is None
    assert b.get(f"/api/images/{img['id']}").status_code == 404  # 원본 이미지 공유 안 함
    assert b.get("/api/contacts", params={"q": "010-0000-1001"}).json()["total"] == 0  # 비공개 휴대전화 검색 차단
    assert b.get("/api/contacts", params={"q": "개인메모"}).json()["total"] == 0
    assert c.get(f"/api/contacts/{cid}").status_code == 404  # 타 부서 차단
    assert b.put(f"/api/contacts/{cid}", json={"fields": {"name": "x"}, "row_version": 1}).status_code == 403
    assert b.delete(f"/api/contacts/{cid}").status_code == 404
    assert b.put(f"/api/contacts/{cid}/share", json={"visibility": "PRIVATE"}).status_code == 404
    # 휴대전화·이미지 공유 허용 시
    assert share(a, cid, "DEPARTMENT", mobile=True, image=True, org=True, position=True, phone=True, email=True, tags=True).status_code == 200
    d = b.get(f"/api/contacts/{cid}").json()
    assert d["fields"]["mobile"] == "010-0000-1001"
    assert b.get(f"/api/images/{img['id']}").status_code == 200
    assert b.get(f"/api/images/{img['id']}", params={"variant": "original"}).status_code == 404  # 원본 파일은 소유자만
    # 공유 철회 → 즉시 차단
    assert share(a, cid, "PRIVATE").status_code == 200
    assert b.get(f"/api/contacts/{cid}").status_code == 404
    assert b.get(f"/api/images/{img['id']}").status_code == 404


def test_selected_share_and_edit_permission(client):
    a = client("ax_a")
    users = {u["username"]: u["id"] for u in a.get("/api/users").json()}
    cid = mk(a, "지정공유인물", company="가상기관")
    assert share(a, cid, "SELECTED", [{"user_id": users["other_c"], "can_edit": True}]).status_code == 200
    c, b = client("other_c"), client("ax_b")
    d = c.get(f"/api/contacts/{cid}").json()
    assert d["can_edit"] is True
    assert b.get(f"/api/contacts/{cid}").status_code == 404
    r = c.put(f"/api/contacts/{cid}", json={"fields": {**d["fields"], "company": "변경기관"}, "row_version": d["row_version"]})
    assert r.status_code == 200
    assert a.get(f"/api/contacts/{cid}").json()["fields"]["company"] == "변경기관"
    assert any(n["kind"] == "SHARED" for n in c.get("/api/notifications").json())
    assert c.delete(f"/api/contacts/{cid}").status_code == 404  # 편집권자도 삭제 불가


def test_organization_share_and_policy(client):
    a, adm = client("ax_a"), client("admin")
    cid = mk(a, "전사공유인물")
    assert share(a, cid, "ORGANIZATION").status_code == 200
    c = client("other_c")
    assert c.get(f"/api/contacts/{cid}").status_code == 200
    assert adm.put("/api/admin/settings", json={"allow_org_share": False}).status_code == 200
    assert c.get(f"/api/contacts/{cid}").status_code == 404  # 정책 비활성 시 즉시 차단
    assert share(a, mk(a), "ORGANIZATION").status_code == 403
    assert adm.put("/api/admin/settings", json={"allow_org_share": True}).status_code == 200


def test_share_requires_purpose(client):
    a = client("ax_a")
    cid = mk(a)
    r = a.put(f"/api/contacts/{cid}/share", json={"visibility": "DEPARTMENT", "share_reason": ""})
    assert r.status_code == 422


def test_admin_cannot_read_private_cards(client):
    a = client("ax_a")
    cid = mk(a, "관리자도못봄")
    adm = client("admin")
    assert adm.get(f"/api/contacts/{cid}").status_code == 404
    assert adm.get("/api/contacts", params={"q": "관리자도못봄"}).json()["total"] == 0
    assert client("ax_a").get("/api/admin/users").status_code == 403


def test_department_change_reevaluates_access(client):
    a, adm = client("ax_a"), client("admin")
    cid = mk(a, "부서이동검증")
    share(a, cid, "DEPARTMENT")
    uname = "mover_" + uuid.uuid4().hex[:4]
    deps = {d["code"]: d["id"] for d in adm.get("/api/admin/departments").json()}
    adm.post("/api/admin/users", json={"username": uname, "display_name": "이동자", "department_id": deps["AX"], "password": "Mover-pass-2026!"})
    m = client(uname, "Mover-pass-2026!")
    assert m.get(f"/api/contacts/{cid}").status_code == 200
    uid = next(u["id"] for u in adm.get("/api/admin/users").json() if u["username"] == uname)
    adm.put(f"/api/admin/users/{uid}", json={"department_id": deps["EXT"]})
    assert m.get(f"/api/contacts/{cid}").status_code == 404
    adm.put(f"/api/admin/users/{uid}", json={"is_active": False})
    assert m.get("/api/auth/me").status_code == 401  # 비활성화 즉시 차단
    assert client().post("/api/auth/login", json={"username": uname, "password": "Mover-pass-2026!"}).status_code == 401


def test_dashboard_excludes_unauthorized(client):
    c = client("other_c")
    d = c.get("/api/dashboard").json()
    names = [x["fields"]["name"] for x in d["recent"]]
    assert "한소희" not in names  # ax_a의 비공개 시드 명함
    assert d["counts"]["visible"] == d["counts"]["mine"] + d["counts"]["shared"]
    all_vis = c.get("/api/contacts", params={"size": 100}).json()["total"]
    assert d["counts"]["visible"] == all_vis


# ---------------- 검색 ----------------
def test_search_chosung_fuzzy_filters(client):
    a = client("ax_a")
    mk(a, "홍길순", company="초성검색기관")
    assert a.get("/api/contacts", params={"q": "ㅎㄱㅅ"}).json()["total"] >= 1
    assert a.get("/api/contacts", params={"q": "초성검색긱관"}).json()["total"] >= 1  # 오타 허용
    assert a.get("/api/contacts", params={"q": "' OR 1=1 --"}).json()["total"] == 0  # SQL 주입 무해
    r = a.get("/api/contacts", params={"scope": "mine", "sort": "name", "size": 2, "page": 1}).json()
    assert len(r["items"]) <= 2 and r["total"] >= 2


def test_ai_search_with_evidence_and_permissions(client):
    a = client("ax_a")
    r = a.get("/api/search/ai", params={"q": "AI 기반 발전설비 고장예측 관련 전문가를 찾아줘"}).json()
    assert r["mode"] == "rule" and r["llm"]["state"] == "NOT_CONFIGURED"
    top = r["results"][0]
    assert top["contact"]["fields"]["name"] == "정해원" and top["evidence"]
    c = client("other_c")  # 정해원은 AX 부서 공유 → 타 부서 결과에 없어야 함
    r2 = c.get("/api/search/ai", params={"q": "발전설비 고장예측 전문가"}).json()
    assert all(x["contact"]["fields"]["name"] != "정해원" for x in r2["results"])
    r3 = a.get("/api/search/ai", params={"q": "신재생에너지 분야의 외부 협력기관을 정리해줘"}).json()
    assert r3["groups"] and r3["results"]
    r4 = a.get("/api/search/ai", params={"q": "최근 담당자가 변경된 협력업체를 알려줘"}).json()
    assert any(e["type"] == "change" for x in r4["results"] for e in x["evidence"])


# ---------------- 접촉 이력 · 인수인계 · 즐겨찾기 ----------------
def test_interactions_visibility(client):
    a = client("ax_a")
    cid = mk(a, "접촉이력인물")
    a.post(f"/api/contacts/{cid}/interactions", json={"met_on": "2026-11-01", "content": "비공개 협의", "visibility": "PRIVATE"})
    a.post(f"/api/contacts/{cid}/interactions", json={"met_on": "2026-11-02", "content": "공유 협의", "visibility": "SHARED"})
    share(a, cid, "DEPARTMENT", interactions=True, org=True, position=True, phone=True, email=True, tags=True)
    b = client("ax_b")
    items = b.get(f"/api/contacts/{cid}/interactions").json()
    assert [i["content"] for i in items] == ["공유 협의"]
    assert b.post(f"/api/contacts/{cid}/interactions", json={"met_on": "2026-11-03", "content": "x"}).status_code == 403
    share(a, cid, "DEPARTMENT", interactions=False, org=True)  # 접촉 이력 공유 해제
    assert b.get(f"/api/contacts/{cid}/interactions").json() == []


def test_handover_flow(client):
    a = client("ax_a")
    users = {u["username"]: u["id"] for u in a.get("/api/users").json()}
    cid = a.post("/api/contacts", json={"fields": {"name": "인계대상", "mobile": "010-0000-4444"}, "memo": "개인메모-이전금지"}).json()["id"]
    iid = a.post(f"/api/contacts/{cid}/interactions", json={"met_on": "2026-10-10", "content": "인계할 협의 내용"}).json()["id"]
    r = a.post("/api/handovers", json={"to_user_id": users["other_c"], "purpose": "인사이동에 따른 업무 인계",
                                       "handover_date": "2026-12-07", "items": [{"contact_id": cid, "interaction_ids": [iid]}]})
    assert r.status_code == 200
    hid = r.json()["id"]
    b = client("ax_b")
    assert b.post(f"/api/handovers/{hid}/accept").status_code == 404  # 지정 인수자만
    c = client("other_c")
    res = c.post(f"/api/handovers/{hid}/accept").json()
    assert res["created"] == 1
    new_id = next(h for h in c.get("/api/handovers").json() if h["id"] == hid)["items"][0]["new_contact_id"]
    d = c.get(f"/api/contacts/{new_id}").json()
    assert d["owned"] and d["fields"]["mobile"] == "" and d["memo"] == ""  # 휴대전화·개인 메모 미이전
    assert c.get(f"/api/contacts/{new_id}/interactions").json()[0]["content"] == "인계할 협의 내용"
    other = mk(client("ax_b"))
    assert a.post("/api/handovers", json={"to_user_id": users["other_c"], "purpose": "타인 명함", "handover_date": "2026-12-07",
                                          "items": [{"contact_id": other}]}).status_code == 404


def test_favorite_copy_and_tags(client):
    a = client("ax_a")
    cid = a.post("/api/contacts", json={"fields": {"name": "즐겨찾기인물"}, "tags": ["태그A", "태그B"]}).json()["id"]
    share(a, cid, "DEPARTMENT")
    b = client("ax_b")
    assert b.post(f"/api/contacts/{cid}/favorite", json={"on": True}).status_code == 200
    assert any(x["id"] == cid for x in b.get("/api/contacts", params={"scope": "favorites"}).json()["items"])
    new = b.post(f"/api/contacts/{cid}/copy").json()["id"]
    assert b.get(f"/api/contacts/{new}").json()["owned"] is True
    assert b.post(f"/api/contacts/{cid}/copy").status_code == 409
    assert any(t["name"] == "태그A" for t in a.get("/api/tags").json())


def test_persons_and_orgs(client):
    a = client("ax_a")
    p = a.get("/api/persons").json()
    assert p and all("person_id" in x for x in p)
    orgs = a.get("/api/organizations").json()
    assert any(o["name"] == "미래전력연구원" for o in orgs)
    assert a.get(f"/api/persons/{p[0]['person_id']}").status_code == 200
    assert client("other_c").get("/api/persons/" + next(x["person_id"] for x in p if x["name"] == "한소희")).status_code == 404


# ---------------- 관리자 · 감사로그 ----------------
def test_admin_status_audit_no_secrets(client):
    adm = client("admin")
    s = adm.get("/api/admin/status").json()
    assert s["database"]["ok"] and s["ocr"]["engines"]
    logs = adm.get("/api/admin/audit", params={"size": 200}).json()
    blob = str(logs)
    assert "Test-only-pass-2026!" not in blob and "wc_session" not in blob
    assert "010-0000" not in blob  # 명함 연락처 미기록
    assert any(x["action"] == "LOGIN" for x in logs["items"])


def test_denied_card_view_is_audited_but_indistinguishable(client):
    a, c, adm = client("ax_a"), client("other_c"), client("admin")
    cid = a.post("/api/contacts", json={"fields": {"name": "차단기록인물", "company": "가상기관"}}).json()["id"]
    r1, r2 = c.get(f"/api/contacts/{cid}"), c.get("/api/contacts/no-such-id")
    assert r1.status_code == r2.status_code == 404 and r1.json() == r2.json()  # 존재 여부 비노출
    logs = adm.get("/api/admin/audit", params={"size": 200}).json()["items"]
    denied = [x for x in logs if x["action"] == "CARD_VIEW" and x["result"] == "DENY"]
    assert {x["target_id"] for x in denied} >= {cid, "no-such-id"}
    assert "차단기록인물" not in str(denied)  # 명함 내용 미기록


def test_admin_reset_password_and_sessions(client):
    adm = client("admin")
    users = {u["username"]: u["id"] for u in adm.get("/api/admin/users").json()}
    uname = "reset_" + uuid.uuid4().hex[:4]
    deps = adm.get("/api/admin/departments").json()
    adm.post("/api/admin/users", json={"username": uname, "display_name": "리셋", "department_id": deps[0]["id"], "password": "Reset-pass-2026!"})
    u = client(uname, "Reset-pass-2026!")
    uid = next(x["id"] for x in adm.get("/api/admin/users").json() if x["username"] == uname)
    temp = adm.post(f"/api/admin/users/{uid}/reset-password").json()["temporary_password"]
    assert u.get("/api/auth/me").status_code == 401  # 세션 폐기
    u2 = client(uname, temp)
    assert u2.get("/api/auth/me").json()["must_change_password"] is True
    assert adm.get("/api/admin/sessions").status_code == 200
    assert users


def test_retention_run(client):
    adm = client("admin")
    assert adm.put("/api/admin/retention/OCR_RAW", json={"days": 30, "enabled": True}).status_code == 200
    assert "OCR_RAW" in adm.post("/api/admin/retention/run").json()["purged"]


def test_metrics_endpoint(client):
    r = client().get("/metrics")
    assert r.status_code == 200 and "wconnect_http_requests_total" in r.text


def test_production_mode_blocks_unsafe_settings():
    from app.config import Settings, validate_settings
    with pytest.raises(RuntimeError) as e:
        validate_settings(Settings(mode="production", database_url="sqlite:///x.db", cookie_secure=False, public_origin="http://x"))
    msg = str(e.value)
    assert "SQLite" in msg and "COOKIE_SECURE" in msg and "https" in msg
    validate_settings(Settings(mode="production", database_url="postgresql+psycopg://u:p@db/w", cookie_secure=True,
                               public_origin="https://wconnect.internal.example"))


def test_header_sso_only_from_trusted_proxy(app, monkeypatch):
    """AUTH_MODE=header: 신뢰 프록시에서 온 헤더만 인정, 그 외 위조 헤더는 401."""
    from fastapi.testclient import TestClient

    from app.config import settings
    monkeypatch.setattr(settings, "auth_mode", "header")
    monkeypatch.setattr(settings, "trusted_proxies", ["198.51.100.0/24"])
    proxy = TestClient(app, headers={"X-WC-Request": "1", "X-Remote-User": "ax_a"}, client=("198.51.100.5", 40000))
    r = proxy.get("/api/auth/me")
    assert r.status_code == 200 and r.json()["username"] == "ax_a"
    forged = TestClient(app, headers={"X-WC-Request": "1", "X-Remote-User": "admin"}, client=("192.0.2.9", 40000))
    assert forged.get("/api/auth/me").status_code == 401
    unknown = TestClient(app, headers={"X-WC-Request": "1", "X-Remote-User": "nobody"}, client=("198.51.100.5", 40000))
    assert unknown.get("/api/auth/me").status_code == 401
