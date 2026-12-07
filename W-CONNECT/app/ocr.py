"""로컬 OCR 엔진 계층.

- paddle_onnx : PaddleOCR PP-OCRv5 한국어 인식 모델(ONNX)을 RapidOCR 런타임으로 로컬 실행 (기본, 신뢰도 제공)
- tesseract   : 로컬 Tesseract(kor+eng) 실행 파일 (설치된 경우, 줄 단위 신뢰도 미제공 → null)
- internal    : 사내 PaddleOCR HTTP 서버(OCR_INTERNAL_URL) — multipart 'file' → {"lines":[{"text","confidence"}]}

런타임에 모델을 외부에서 내려받지 않는다. 모델 파일이 없으면 해당 엔진은 '사용 불가'로 표시된다.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from .config import settings

KOREAN_REC = "korean_PP-OCRv5_rec_mobile.onnx"
KOREAN_REC_SHA256 = "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b"


class OcrUnavailable(RuntimeError):
    pass


_lock = threading.Lock()
_rapid = None


def _rapid_status() -> tuple[bool, str]:
    try:
        import rapidocr  # noqa: F401
        import onnxruntime  # noqa: F401
    except Exception:
        return False, "rapidocr/onnxruntime 패키지 미설치"
    p = settings.ocr_model_dir / KOREAN_REC
    if not p.exists():
        return False, f"한국어 인식 모델 없음: models/ocr/{KOREAN_REC} (scripts/fetch_models 실행 필요)"
    return True, "PaddleOCR PP-OCRv5 한국어 모델 (ONNX Runtime, CPU)"


def _tesseract_cmd() -> str | None:
    if settings.tesseract_cmd and Path(settings.tesseract_cmd).exists():
        return settings.tesseract_cmd
    found = shutil.which("tesseract")
    if found:
        return found
    win = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    return str(win) if win.exists() else None


def engines_status() -> list[dict]:
    ok, msg = _rapid_status()
    tcmd = _tesseract_cmd()
    return [
        {"id": "paddle_onnx", "name": "PaddleOCR(ONNX) 로컬", "available": ok, "detail": msg},
        {"id": "tesseract", "name": "Tesseract 로컬", "available": bool(tcmd),
         "detail": "설치됨" if tcmd else "미설치 (선택 사항)"},
        {"id": "internal", "name": "사내 PaddleOCR 서버", "available": bool(settings.ocr_internal_url),
         "detail": "OCR_INTERNAL_URL 설정됨(연결은 실행 시 확인)" if settings.ocr_internal_url else "미설정 (EXTERNAL_INTEGRATION_REQUIRED)"},
    ]


def default_engine() -> str | None:
    pref = settings.ocr_engine
    st = {e["id"]: e["available"] for e in engines_status()}
    if pref != "auto":
        return pref if st.get(pref) else None
    for e in ("internal", "paddle_onnx", "tesseract"):
        if st.get(e):
            return e
    return None


def _get_rapid():
    global _rapid
    with _lock:
        if _rapid is None:
            ok, msg = _rapid_status()
            if not ok:
                raise OcrUnavailable(msg)
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
            logging.getLogger("RapidOCR").setLevel(logging.WARNING)
            _rapid = RapidOCR(params={
                "Global.log_level": "warning",
                "Rec.lang_type": LangRec.KOREAN,
                "Rec.ocr_version": OCRVersion.PPOCRV5,
                "Rec.model_type": ModelType.MOBILE,
                "Rec.model_path": str(settings.ocr_model_dir / KOREAN_REC),
            })
        return _rapid


def _sort_lines(lines: list[dict]) -> list[dict]:
    # 위→아래, 같은 줄은 왼→오른쪽
    def key(x):
        b = x.get("box") or [[0, 0]]
        return (round(min(p[1] for p in b) / 18), min(p[0] for p in b))
    return sorted(lines, key=key)


def run_paddle_onnx(path: Path) -> list[dict]:
    eng = _get_rapid()
    with _lock:  # onnx 세션 공유 — 순차 처리
        r = eng(str(path))
    if r is None or r.txts is None:
        return []
    out = []
    for txt, score, box in zip(r.txts, r.scores, r.boxes):
        if str(txt).strip():
            out.append({"text": str(txt).strip(), "confidence": round(float(score), 4),
                        "box": [[int(p[0]), int(p[1])] for p in box]})
    return _sort_lines(out)


def run_tesseract(path: Path) -> list[dict]:
    exe = _tesseract_cmd()
    if not exe:
        raise OcrUnavailable("Tesseract 미설치")
    res = subprocess.run([exe, str(path), "stdout", "-l", os.getenv("OCR_LANG", "kor+eng"), "--psm", "6"],
                         capture_output=True, timeout=60, check=True)
    return [{"text": ln.strip(), "confidence": None} for ln in res.stdout.decode("utf-8", "replace").splitlines() if ln.strip()]


def run_internal(path: Path) -> list[dict]:
    import httpx
    if not settings.ocr_internal_url:
        raise OcrUnavailable("OCR_INTERNAL_URL 미설정")
    with open(path, "rb") as f:
        r = httpx.post(settings.ocr_internal_url, files={"file": ("card.jpg", f, "image/jpeg")}, timeout=90, trust_env=False)
    r.raise_for_status()
    lines = r.json().get("lines")
    if not isinstance(lines, list):
        raise ValueError("내부 OCR 응답 형식 오류")
    out = []
    for x in lines[:500]:
        t = str(x.get("text", "")).strip()[:500]
        c = x.get("confidence")
        if t:
            out.append({"text": t, "confidence": float(c) if isinstance(c, (int, float)) else None})
    return out


def recognize(path: Path, engine: str | None = None) -> tuple[str, list[dict]]:
    engine = engine or default_engine()
    if not engine:
        raise OcrUnavailable("사용 가능한 OCR 엔진이 없습니다. 직접 입력으로 등록할 수 있습니다")
    fn = {"paddle_onnx": run_paddle_onnx, "tesseract": run_tesseract, "internal": run_internal}.get(engine)
    if not fn:
        raise OcrUnavailable("알 수 없는 OCR 엔진")
    return engine, fn(path)


def recognize_image(im, engine: str | None = None) -> tuple[str, list[dict]]:
    fd, name = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    try:
        im.save(name, format="JPEG", quality=92)
        return recognize(Path(name), engine)
    finally:
        os.unlink(name)
