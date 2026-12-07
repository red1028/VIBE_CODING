"""Python 설치 없이 실행되는 Windows 휴대용 패키지 생성: dist/W-CONNECT_v1.0_Windows_x64_portable.zip

구성: python/ (python.org 공식 embeddable Python 3.12.10 + 런타임 패키지) + 앱 소스 + 로컬 OCR 모델.
받는 PC에서는 압축을 풀고 start-demo.cmd 를 더블클릭하면 된다(인터넷·Python 설치·관리자 권한·Docker 불필요).

빌드 PC 요구: Windows x64, Python 3.12(py -3.12), 인터넷(embeddable zip·패키지) 또는 --embed/--wheels 로 반입 파일 지정.
사용법:
  python scripts/build_portable.py
  python scripts/build_portable.py --embed D:/반입/python-3.12.10-embed-amd64.zip --wheels D:/반입/wheels
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_submission import included, scan  # noqa: E402  같은 포함 규칙·비밀정보 검사 사용

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
STAGE = DIST / "portable" / "W-CONNECT"
OUT = DIST / "W-CONNECT_v1.0_Windows_x64_portable.zip"
EMBED_NAME = "python-3.12.10-embed-amd64.zip"
EMBED_URL = "https://www.python.org/ftp/python/3.12.10/" + EMBED_NAME
# 2026-12-07 python.org에서 HTTPS로 받은 파일의 SHA-256(다른 파일이면 빌드 중단)
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
MODEL = ROOT / "models" / "ocr" / "korean_PP-OCRv5_rec_mobile.onnx"
# python312._pth: 경로를 이 목록으로 고정(환경변수 PYTHONPATH 무시). '..' = 앱 루트
PTH = "python312.zip\n.\nLib\\site-packages\n..\nimport site\n"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def arg(name: str) -> str | None:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def get_embed() -> Path:
    src = arg("--embed")
    p = Path(src) if src else DIST / "cache" / EMBED_NAME
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        print("embeddable Python 내려받기:", EMBED_URL, flush=True)
        try:
            urllib.request.urlretrieve(EMBED_URL, p)
        except Exception:   # 회사망 인증서 등으로 urllib이 실패하면 curl(Windows 기본 포함)
            subprocess.run(["curl", "-sSL", "-o", str(p), EMBED_URL], check=True)
    got = sha256(p)
    if got != EMBED_SHA256:
        raise SystemExit(f"embeddable Python SHA-256 불일치: {got}")
    return p


def main() -> int:
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Windows의 Python 3.12로 실행하세요(패키지 바이너리 호환)")
    if not MODEL.exists():
        raise SystemExit("OCR 모델이 없습니다: python scripts/fetch_models.py 먼저 실행")
    files = sorted(p for p in ROOT.rglob("*") if included(p))
    problems = scan(files)
    if problems:
        print("비밀정보 의심 항목 — 중단:\n" + "\n".join("  " + x for x in problems))
        return 1
    if STAGE.parent.exists():
        shutil.rmtree(STAGE.parent)
    py = STAGE / "python"
    py.mkdir(parents=True)
    with zipfile.ZipFile(get_embed()) as z:
        z.extractall(py)
    (py / "python312._pth").write_text(PTH, encoding="ascii")
    print("런타임 패키지 설치 → python/Lib/site-packages", flush=True)
    cmd = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-warn-script-location",
           "--only-binary=:all:", "--target", str(py / "Lib" / "site-packages"), "-r", str(ROOT / "requirements.txt")]
    if arg("--wheels"):
        cmd += ["--no-index", "--find-links", arg("--wheels")]
    subprocess.run(cmd, check=True)
    for f in files:
        dst = STAGE / f.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
    (STAGE / "models" / "ocr").mkdir(parents=True, exist_ok=True)
    shutil.copy2(MODEL, STAGE / "models" / "ocr" / MODEL.name)
    # 휴대용 패키지에는 실행에 필요 없는 캐시·테스트 빌드물 제거
    for d in list(STAGE.rglob("__pycache__")):
        shutil.rmtree(d, ignore_errors=True)
    print("ZIP 압축", flush=True)
    OUT.unlink(missing_ok=True)
    n = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(STAGE.rglob("*")):
            if f.is_file():
                z.write(f, "W-CONNECT/" + f.relative_to(STAGE).as_posix())
                n += 1
    digest = sha256(OUT)
    (OUT.parent / (OUT.name + ".sha256")).write_text(f"{digest}  {OUT.name}\n", encoding="ascii")
    print(f"생성: {OUT}  파일 {n}개  {OUT.stat().st_size / 1048576:.1f} MiB  sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
