"""시연·테스트용 가상 명함 이미지 생성기.

모든 인물·기관·연락처는 가상이다. 이메일은 예약 도메인(.example), 전화번호는 010-0000-XXXX 형식의 테스트 값.
출력: samples/cards/*.png, samples/cards/15_scan_two_pages.pdf, samples/manifest.json(정답 필드: OCR 평가용)
사용법: python scripts/generate_samples.py
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples" / "cards"
FONT_CANDIDATES = ["C:/Windows/Fonts/malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/System/Library/Fonts/AppleSDGothicNeo.ttc"]
BOLD_CANDIDATES = ["C:/Windows/Fonts/malgunbd.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"] + FONT_CANDIDATES


def font(size, bold=False):
    for p in (BOLD_CANDIDATES if bold else FONT_CANDIDATES):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    raise SystemExit("한글 글꼴이 필요합니다(맑은 고딕/나눔고딕/Noto CJK)")


def card(spec: dict, accent="#1d4ed8") -> Image.Image:
    W, H = 1050, 600
    im = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 18, H], fill=accent)
    y = 56
    if spec.get("company_line"):
        d.text((70, y), spec["company_line"], font=font(30, True), fill="#0f2a4a")
        y += 48
    if spec.get("company_sub"):
        d.text((70, y), spec["company_sub"], font=font(22), fill="#475569")
    y = 175
    d.text((70, y), spec["name_line"], font=font(54, True), fill="#0b1220")
    if spec.get("name_sub"):
        d.text((70 + d.textlength(spec["name_line"], font=font(54, True)) + 26, y + 22), spec["name_sub"], font=font(26), fill="#334155")
    y = 262
    for ln in spec.get("role_lines", []):
        d.text((70, y), ln, font=font(28), fill="#1e293b")
        y += 42
    y = max(y + 30, 390)
    for ln in spec.get("contact_lines", []):
        d.text((70, y), ln, font=font(25), fill="#1e293b")
        y += 38
    return im


SPECS = {
    "01_kr_basic": dict(
        company_line="한빛에너지기술(주)", name_line="김민준", role_lines=["스마트발전사업부 · 책임연구원"],
        contact_lines=["M. 010-0000-1234   T. 02-000-1234   F. 02-000-1235", "minjun.kim@hanbit-energy.example   www.hanbit-energy.example",
                       "(우) 04500 서울특별시 가상구 테스트로 123"],
        expect=dict(name="김민준", company="한빛에너지기술(주)", department="스마트발전사업부", position="책임연구원",
                    mobile="010-0000-1234", phone="02-000-1234", fax="02-000-1235", email="minjun.kim@hanbit-energy.example",
                    website="www.hanbit-energy.example", postal_code="04500")),
    "02_en_basic": dict(
        company_line="Bluefield Grid Solutions Inc.", name_line="Emily Carter", role_lines=["Senior Manager", "Business Development"],
        contact_lines=["Mobile +82 10-0000-2002   Tel +82 2-000-2002", "emily.carter@bluefield-grid.example",
                       "12F, 100 Sample-ro, Jung-gu, Seoul, Korea"],
        expect=dict(name="Emily Carter", company_en="Bluefield Grid Solutions Inc.", position="Senior Manager",
                    department="Business Development", mobile="+82 10-0000-2002", email="emily.carter@bluefield-grid.example")),
    "03_mixed": dict(
        company_line="미래전력연구원", company_sub="Future Power Research Institute", name_line="이서연", name_sub="Seoyeon Lee",
        role_lines=["디지털전환팀 · 선임연구원"],
        contact_lines=["M. 010-0000-3003   T. 042-000-3003", "seoyeon.lee@fpri.example", "대전광역시 가상구 연구로 45"],
        expect=dict(name="이서연", name_en="Seoyeon Lee", company="미래전력연구원", company_en="Future Power Research Institute",
                    department="디지털전환팀", position="선임연구원", mobile="010-0000-3003", email="seoyeon.lee@fpri.example")),
    "04_change_before": dict(
        company_line="그린수소솔루션(주)", name_line="박지훈", role_lines=["사업개발팀 · 과장"],
        contact_lines=["M. 010-0000-4004   T. 031-000-4004", "jihoon.park@greenh2.example", "경기도 가상시 수소로 77"],
        expect=dict(name="박지훈", company="그린수소솔루션(주)", department="사업개발팀", position="과장", mobile="010-0000-4004",
                    phone="031-000-4004", email="jihoon.park@greenh2.example")),
    "05_change_after": dict(
        company_line="그린수소솔루션(주)", name_line="박지훈", role_lines=["전략기획실 · 차장"],
        contact_lines=["M. 010-0000-4004   T. 031-000-4100", "jihoon.park@greenh2.example", "경기도 가상시 수소로 77"],
        expect=dict(name="박지훈", company="그린수소솔루션(주)", department="전략기획실", position="차장", mobile="010-0000-4004",
                    phone="031-000-4100", email="jihoon.park@greenh2.example")),
    "07_same_name_other": dict(
        company_line="동해풍력엔지니어링", name_line="김민준", role_lines=["풍력설계팀 · 대리"],
        contact_lines=["M. 010-0000-7007", "minjun@donghae-wind.example", "강원특별자치도 가상시 바람길 9"],
        expect=dict(name="김민준", company="동해풍력엔지니어링", department="풍력설계팀", position="대리", mobile="010-0000-7007",
                    email="minjun@donghae-wind.example")),
    "08_moved_before": dict(
        company_line="한빛스마트그리드협회", name_line="최유나", role_lines=["정책연구팀 · 팀장"],
        contact_lines=["M. 010-0000-8008   T. 02-000-8008", "yuna.choi@hbsg.example"],
        expect=dict(name="최유나", company="한빛스마트그리드협회", department="정책연구팀", title="팀장", mobile="010-0000-8008",
                    email="yuna.choi@hbsg.example")),
    "09_moved_after": dict(
        company_line="서해해상풍력(주)", name_line="최유나", role_lines=["대외협력실 · 실장"],
        contact_lines=["M. 010-0000-8008   T. 041-000-8800", "yuna.choi@seohae-wind.example"],
        expect=dict(name="최유나", company="서해해상풍력(주)", department="대외협력실", title="실장", mobile="010-0000-8008",
                    email="yuna.choi@seohae-wind.example")),
    "10_contact_changed": dict(
        company_line="미래전력연구원", company_sub="Future Power Research Institute", name_line="이서연", name_sub="Seoyeon Lee",
        role_lines=["디지털전환팀 · 선임연구원"],
        contact_lines=["M. 010-0000-3333   T. 042-000-3030", "seoyeon.lee@fpri.example", "대전광역시 가상구 연구로 45"],
        expect=dict(name="이서연", mobile="010-0000-3333", phone="042-000-3030", email="seoyeon.lee@fpri.example")),
    "11_tilted": dict(
        company_line="한빛에너지기술(주)", name_line="정우진", role_lines=["설비진단팀 · 선임"],
        contact_lines=["M. 010-0000-1111   T. 02-000-1111", "woojin.jung@hanbit-energy.example"],
        expect=dict(name="정우진", company="한빛에너지기술(주)", department="설비진단팀", position="선임", mobile="010-0000-1111",
                    email="woojin.jung@hanbit-energy.example")),
    "12_lowres": dict(
        company_line="에코태양광(주)", name_line="강하은", role_lines=["영업팀 · 과장"],
        contact_lines=["M. 010-0000-1212", "haeun.kang@ecosolar.example"],
        expect=dict(name="강하은", mobile="010-0000-1212", email="haeun.kang@ecosolar.example")),
    "13_double_front": dict(
        company_line="미래에너지재단", name_line="송지아", role_lines=["국제협력팀 · 매니저"],
        contact_lines=["M. 010-0000-1313   T. 02-000-1313", "jia.song@fef.example"],
        expect=dict(name="송지아", company="미래에너지재단", department="국제협력팀", position="매니저", mobile="010-0000-1313",
                    email="jia.song@fef.example")),
    "14_double_back": dict(
        company_line="Future Energy Foundation", name_line="Jia Song", role_lines=["Manager", "International Cooperation Team"],
        contact_lines=["Mobile +82 10-0000-1313", "jia.song@fef.example"],
        expect=dict(name="Jia Song", company_en="Future Energy Foundation", email="jia.song@fef.example")),
}


def tilt(im: Image.Image) -> Image.Image:
    """어두운 책상 위에 기울어진 명함(원근·회전) — 경계 검출/원근 보정 시연용"""
    bg = Image.new("RGB", (1500, 1100), "#3b3f46")
    rot = im.rotate(9, expand=True, fillcolor="#3b3f46", resample=Image.Resampling.BICUBIC)
    bg.paste(rot, (150, 160))
    return bg.filter(ImageFilter.GaussianBlur(0.6))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key, spec in SPECS.items():
        im = card(spec, accent="#0f766e" if "en" in key or "back" in key else "#1d4ed8")
        if key == "11_tilted":
            im = tilt(im)
        if key == "12_lowres":
            im = im.resize((360, 206), Image.Resampling.BILINEAR)
        path = OUT / f"{key}.png"
        im.save(path, optimize=True)
        manifest[key] = {"file": f"cards/{key}.png", "expect": spec["expect"]}
    # 06: 01번 명함의 재스캔(약간 다른 촬영) — 동일 인물·동일 정보 / 유사 이미지
    src = Image.open(OUT / "01_kr_basic.png").convert("RGB")
    re = src.rotate(0.8, expand=False, fillcolor="#ffffff").resize((1040, 594)).filter(ImageFilter.GaussianBlur(0.4))
    re.save(OUT / "06_rescan_of_01.png", optimize=True)
    manifest["06_rescan_of_01"] = {"file": "cards/06_rescan_of_01.png", "expect": SPECS["01_kr_basic"]["expect"]}
    # 15: 2쪽 스캔 PDF (02, 03)
    pages = [Image.open(OUT / "02_en_basic.png").convert("RGB"), Image.open(OUT / "03_mixed.png").convert("RGB")]
    pages[0].save(OUT / "15_scan_two_pages.pdf", save_all=True, append_images=pages[1:], resolution=200)
    manifest["15_scan_two_pages"] = {"file": "cards/15_scan_two_pages.pdf", "pages": 2}
    (ROOT / "samples" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(manifest)} samples → {OUT}")


if __name__ == "__main__":
    main()
