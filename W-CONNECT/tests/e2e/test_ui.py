"""브라우저 E2E (Playwright). 실제 서버를 127.0.0.1에 띄우고 설치된 Edge/Chrome으로 검증한다.

실행: python -m pytest tests/e2e -q   (브라우저: E2E_BROWSER_CHANNEL=msedge|chrome, 기본 msedge)
스크린샷: docs/screenshots/*.png
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

pw = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "screenshots"
PW = "Wconnect-demo-2026!"
MENUS = ["dashboard", "register", "mine", "shared", "orgs", "persons", "duplicates", "network", "ai", "history", "interactions",
         "favorites", "handover", "settings"]


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def server():
    port = free_port()
    data = tempfile.mkdtemp(prefix="wconnect_e2e_")
    env = dict(os.environ, APP_MODE="demo", DATA_DIR=data, DATABASE_URL=f"sqlite:///{Path(data, 'e2e.db').as_posix()}",
               DEMO_PASSWORD=PW, RATE_LIMIT_PER_MINUTE="100000", LOGIN_RATE_PER_MINUTE="1000", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            if httpx.get(base + "/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        proc.kill()
        raise RuntimeError("server did not start")
    yield base
    proc.terminate()
    proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(channel=os.getenv("E2E_BROWSER_CHANNEL", "msedge"), headless=True)
        yield b
        b.close()


def new_page(browser, server, viewport=(1440, 900), errors=None):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, locale="ko-KR", timezone_id="Asia/Seoul")
    page = ctx.new_page()
    if errors is not None:
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server + "/")
    return page


def login(page, user):
    page.fill("#lu", user)
    page.fill("#lp", PW)
    page.click("form[aria-label='로그인'] button[type=submit]")
    page.wait_for_selector("nav[aria-label='주 메뉴']")
    page.wait_for_selector("#content h1")
    page.wait_for_timeout(400)
    if page.locator("dialog[open]").count():
        page.locator("dialog[open] .df .btn.primary").click()


def assert_icons_sized(page, limit=48):
    """아이콘(svg.ic)이 문맥 CSS 누락으로 거대하게 렌더링되지 않는지 확인."""
    for box in (el.bounding_box() for el in page.locator("svg.ic").all()):
        assert box is None or (box["width"] <= limit and box["height"] <= limit), box


def shot(page, name):
    assert_icons_sized(page)
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=False)


def test_login_failure_message(browser, server):
    page = new_page(browser, server)
    page.fill("#lu", "ax_a")
    page.fill("#lp", "wrong")
    page.click("form[aria-label='로그인'] button[type=submit]")
    page.wait_for_selector("[role=alert]:not([hidden])")
    assert "올바르지" in page.inner_text("[role=alert]:not([hidden])")
    shot(page, "01_login")
    page.context.close()


def test_all_menus_render_without_errors(browser, server):
    errors = []
    page = new_page(browser, server, errors=errors)
    login(page, "admin")
    for m in MENUS + ["admin", "admin?tab=users", "admin?tab=audit", "admin?tab=settings", "admin?tab=sessions", "admin?tab=depts", "search?q=미래"]:
        page.goto(f"{server}/#/{m}")
        page.wait_for_selector('#content h1')
        page.wait_for_timeout(250)
        assert not page.locator("#content .empty b:has-text('화면을 불러오지 못했습니다')").count(), m
        sw = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert sw <= 1, f"horizontal scroll on {m}: {sw}"
        assert_icons_sized(page)
    page.goto(server + "/#/admin")
    page.wait_for_selector("text=PaddleOCR(ONNX) 로컬")
    shot(page, "14_admin_status")
    page.goto(server + "/#/admin?tab=audit")
    page.wait_for_selector("code:has-text('LOGIN')")
    shot(page, "15_admin_audit")
    assert not errors, errors
    page.context.close()


def test_full_demo_scenario(browser, server):
    errors = []
    page = new_page(browser, server, errors=errors)
    login(page, "ax_a")
    page.wait_for_selector(".kpis")
    shot(page, "02_dashboard")
    # 1) 등록 + 실제 OCR
    page.goto(server + "/#/register")
    page.set_input_files("#filein", str(ROOT / "samples/cards/04_change_before.png"))
    page.wait_for_selector("button:has-text('OCR 인식 실행')")
    page.click("button:has-text('OCR 인식 실행')")
    page.wait_for_selector(".ocrlines", timeout=60000)
    assert page.input_value("#f_name") == "박지훈"
    assert page.input_value("#f_email") == "jihoon.park@greenh2.example"
    page.wait_for_selector("text=후보가 없습니다")
    # 사용자 검토·수정: OCR이 놓친 항목은 원본 이미지와 비교해 직접 보완
    if not page.input_value("#f_position"):
        page.fill("#f_department", "사업개발팀")
        page.fill("#f_position", "과장")
    shot(page, "03_register_ocr")
    page.click("button:has-text('검토 완료 · 저장')")
    page.wait_for_selector("text=저장 완료")
    # 2) 동일 명함 재등록 → 완전 중복
    page.set_input_files("#filein", str(ROOT / "samples/cards/04_change_before.png"))
    page.locator("dialog[open] .btn.primary").click()  # 같은 파일 재업로드 확인
    page.wait_for_selector(".qitem:nth-child(2)")
    page.locator(".qitem").nth(1).click()
    page.click("button:has-text('OCR 인식 실행')")
    page.wait_for_selector("text=완전 중복(동일 이미지)", timeout=60000)
    page.locator(".cand.top").scroll_into_view_if_needed()
    shot(page, "04_duplicate_exact")
    page.click("button:has-text('검토 완료 · 저장')")  # 기본 선택: 등록하지 않음
    page.wait_for_selector(".qitem .badge:has-text('등록 안 함')")
    # 3) 변경된 명함 → 새 버전
    page.set_input_files("#filein", str(ROOT / "samples/cards/05_change_after.png"))
    page.wait_for_selector(".qitem:nth-child(3)")
    page.locator(".qitem").nth(2).click()
    page.click("button:has-text('OCR 인식 실행')")
    page.wait_for_selector("text=동일 인물 · 정보 변경", timeout=60000)
    page.locator(".cand.top").scroll_into_view_if_needed()
    shot(page, "05_duplicate_changed")
    page.click("button:has-text('검토 완료 · 저장')")
    page.wait_for_selector("text=기존 명함 v2로 갱신")
    page.click("a:has-text('저장된 명함 보기')")
    page.wait_for_selector("text=변경 이력 타임라인")
    assert page.locator(".diff-new:has-text('차장')").count()
    page.locator("h2:has-text('변경 이력 타임라인')").scroll_into_view_if_needed()
    shot(page, "06_card_detail_versions")
    card_url = page.url
    # 4) 부서 공유
    page.click("button:has-text('공유 설정')")
    page.select_option("dialog[open] select[aria-label='공유 범위']", "DEPARTMENT")
    page.fill("dialog[open] input[placeholder^='예: 공동연구']", "수소 사업 협력 담당자 공유")
    shot(page, "07_share_dialog")
    page.click("dialog[open] button:has-text('적용')")
    page.wait_for_selector(".badge:has-text('부서 공유')")
    # 5) 접촉 이력
    page.click("summary:has-text('접촉 이력 등록')")
    page.fill("textarea[required]", "수소 혼소 실증 협력 범위 협의")
    page.click("button:has-text('기록 저장')")
    page.wait_for_selector("text=수소 혼소 실증 협력 범위 협의")
    page.context.close()
    # 6) 같은 부서 사용자 B: 조회 가능, 휴대전화 비공개
    p2 = new_page(browser, server, errors=errors)
    login(p2, "ax_b")
    p2.goto(card_url)
    p2.wait_for_selector("text=공유받은 명함")
    assert p2.locator("text=010-0000-4004").count() == 0
    shot(p2, "08_shared_view_ax_b")
    p2.goto(server + "/#/search?q=" + "박지훈")
    p2.wait_for_selector("text=총 1건")
    p2.context.close()
    # 7) 타 부서 사용자 C: 차단
    p3 = new_page(browser, server, errors=errors)
    login(p3, "other_c")
    p3.goto(card_url)
    p3.wait_for_selector("text=조회 권한이 없거나 존재하지 않는 항목입니다")
    shot(p3, "09_blocked_other_c")
    p3.goto(server + "/#/ai")
    p3.click("#content button.tag:has-text('신재생에너지 분야')")
    p3.wait_for_selector("text=기관별 정리")
    shot(p3, "10_ai_search")
    p3.context.close()
    assert not [e for e in errors if "404" not in e], errors


def test_mobile_and_dark_mode(browser, server):
    errors = []
    page = new_page(browser, server, viewport=(390, 844), errors=errors)
    login(page, "ax_a")
    page.wait_for_selector(".kpis")
    for m in ["dashboard", "register", "mine", "ai"]:
        page.goto(f"{server}/#/{m}")
        page.wait_for_selector('#content h1')
        page.wait_for_timeout(200)
        sw = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert sw <= 1, f"mobile horizontal scroll on {m}: {sw}"
    page.goto(server + "/#/dashboard")
    page.wait_for_selector(".kpis")
    shot(page, "11_mobile_dashboard")
    page.click("button[aria-label='메뉴 펼치기/접기']")
    page.wait_for_timeout(300)
    shot(page, "12_mobile_menu")
    page.context.close()
    page = new_page(browser, server, errors=errors)
    login(page, "ax_b")
    page.click("button[aria-label='다크 모드 전환']")
    page.wait_for_selector('html[data-theme=dark]')
    page.goto(server + "/#/mine")
    page.wait_for_selector(".bcard")
    shot(page, "13_dark_mode")
    page.click("button[aria-label='다크 모드 전환']")
    page.context.close()
    assert not errors, errors


def test_keyboard_navigation(browser, server):
    page = new_page(browser, server)
    login(page, "ax_b")
    page.reload()
    page.wait_for_selector("#content h1")
    page.wait_for_timeout(300)
    if page.locator("dialog[open]").count():
        page.keyboard.press("Escape")  # 대화상자는 Esc로 닫힘
        page.wait_for_timeout(200)
        assert page.locator("dialog[open]").count() == 0
    first = page.evaluate("[...document.querySelectorAll('a[href],button,input,select,textarea,[tabindex]')]"
                          ".filter(e => !e.disabled && e.tabIndex >= 0 && e.offsetParent !== null || e.className === 'skip')[0].className")
    assert first == "skip"  # 첫 번째 탭 이동 대상은 '본문 바로가기'
    page.focus("a.skip")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    assert page.evaluate("document.activeElement.id") in ("content", "")
    labels = page.evaluate("[...document.querySelectorAll('button')].filter(b => !b.textContent.trim() && !b.getAttribute('aria-label')).length")
    assert labels == 0
    page.context.close()


def test_ai_assistant_panel(browser, server):
    """어느 화면에서나 여는 AI 도우미: 권한 범위 결과·근거 표시, 카드 이동, Esc 닫기, 레이아웃 깨짐 없음."""
    errors = []
    page = new_page(browser, server, errors=errors)
    login(page, "ax_a")
    page.goto(server + "/#/mine")
    page.wait_for_selector(".bcard")
    btn = page.locator("button.assist-btn")
    assert btn.get_attribute("aria-expanded") == "false"
    btn.click()
    page.wait_for_selector("aside.assist:not([hidden])")
    assert btn.get_attribute("aria-expanded") == "true"
    page.locator("aside.assist button.tag").first.click()
    page.wait_for_selector("aside.assist .msg.bot .hit a[href^='#/card/']", timeout=30000)
    assert page.locator("aside.assist .msg.me").count() == 1
    assert "명을 찾았습니다" in page.inner_text("aside.assist .assist-log") or page.locator("aside.assist .msg.bot").count() >= 2
    sw = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert sw <= 1, sw
    shot(page, "16_ai_assistant")
    page.fill("aside.assist input", "존재하지않는키워드쿼리")
    page.keyboard.press("Enter")
    page.wait_for_selector("text=조건에 맞는 인물을 찾지 못했습니다")
    page.locator("aside.assist .hit a").first.click()
    page.wait_for_selector("text=변경 이력 타임라인")
    page.locator("aside.assist input").focus()
    page.keyboard.press("Escape")
    page.wait_for_selector("aside.assist", state="hidden")
    assert btn.get_attribute("aria-expanded") == "false"
    page.context.close()
    assert not errors, errors
