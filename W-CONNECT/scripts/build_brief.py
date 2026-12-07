"""설명자료 PDF 생성: docs/brief/brief.html → dist/W-CONNECT-설명자료.pdf (A4, 5쪽 이내 확인).
설치된 Microsoft Edge를 Playwright로 구동한다(브라우저 다운로드 없음). 필요: pip install -r requirements-dev.txt
사용법: python scripts/build_brief.py
"""
import sys
from pathlib import Path

import pypdfium2 as pdfium
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "brief" / "brief.html"
OUT = ROOT / "dist" / "W-CONNECT-설명자료.pdf"
MAX_PAGES = 5


def main() -> int:
    OUT.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page()
        page.goto(SRC.as_uri())
        page.wait_for_load_state("networkidle")
        overflow = page.eval_on_selector_all(
            ".page", "els => els.map((e, i) => e.scrollHeight > e.clientHeight + 2 ? i + 1 : 0).filter(Boolean)")
        page.pdf(path=str(OUT), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
    n = len(pdfium.PdfDocument(str(OUT)))
    print(f"생성: {OUT}  {n}쪽  {OUT.stat().st_size / 1024:.0f} KB")
    if overflow:
        print(f"경고: 내용이 넘치는 쪽 {overflow}")
    if n > MAX_PAGES or overflow:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
