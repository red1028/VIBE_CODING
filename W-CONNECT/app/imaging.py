"""명함 이미지 검증·전처리.

- 실제 파일 시그니처 + 확장자 + 디코딩 검사, 픽셀 수 제한(압축 폭탄 방지)
- EXIF 방향 보정 후 EXIF 제거 재인코딩(원본 바이트는 저장하지 않음)
- OpenCV: 명함 경계(사각형) 검출 → 원근 보정/자동 크롭, 기울기 보정, 노이즈 제거, 명암(CLAHE) 보정
- 품질 검사: 해상도, 선명도(Laplacian 분산), 밝기
"""
from __future__ import annotations

import hashlib
import io

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000
MAX_SIDE = 2400
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

SIGNATURES = {
    "JPEG": (b"\xff\xd8\xff",),
    "PNG": (b"\x89PNG\r\n\x1a\n",),
    "WEBP": (b"RIFF",),
    "PDF": (b"%PDF-",),
}
EXT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "pdf": "PDF"}


class ImageError(ValueError):
    pass


def sniff(raw: bytes, filename: str) -> str:
    ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    kind = None
    for k, sigs in SIGNATURES.items():
        if any(raw.startswith(s) for s in sigs):
            if k == "WEBP" and raw[8:12] != b"WEBP":
                continue
            kind = k
            break
    if not kind:
        raise ImageError("지원하지 않는 파일 형식입니다 (JPG, PNG, WebP, PDF)")
    if ext and EXT.get(ext) != kind:
        raise ImageError("파일 확장자와 실제 형식이 일치하지 않습니다")
    return kind


def decode(raw: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(raw)) as src:
            if src.format not in ("JPEG", "PNG", "WEBP"):
                raise ImageError("지원하지 않는 이미지 형식입니다")
            if src.width * src.height > MAX_PIXELS:
                raise ImageError("이미지 해상도가 너무 큽니다")
            src.load()
            im = ImageOps.exif_transpose(src).convert("RGB")
    except ImageError:
        raise
    except Exception as e:  # 손상·위조 이미지
        raise ImageError("이미지를 해석할 수 없습니다 (손상되었거나 위조된 파일)") from e
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    return im


def pdf_pages(raw: bytes, max_pages: int) -> list[Image.Image]:
    import pypdfium2 as pdfium
    try:
        pdf = pdfium.PdfDocument(raw)
    except Exception as e:
        raise ImageError("PDF를 열 수 없습니다") from e
    try:
        n = len(pdf)
        if n == 0:
            raise ImageError("빈 PDF입니다")
        if n > max_pages:
            raise ImageError(f"PDF는 최대 {max_pages}쪽까지 처리합니다")
        out = []
        for i in range(n):
            page = pdf[i]
            w, h = page.get_size()
            if w * h > 2000 * 2000:  # pt 단위, 비정상 대형 페이지 차단
                raise ImageError("PDF 페이지 크기가 비정상적입니다")
            scale = min(4.0, MAX_SIDE / max(w, h))
            out.append(page.render(scale=scale).to_pil().convert("RGB"))
        return out
    finally:
        pdf.close()


def dhash(im: Image.Image) -> str:
    small = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(small.getdata())
    v = 0
    for y in range(8):
        for x in range(8):
            v = (v << 1) | int(px[y * 9 + x] > px[y * 9 + x + 1])
    return f"{v:016x}"


def phash_distance(a: str, b: str) -> int:
    try:
        return (int(a, 16) ^ int(b, 16)).bit_count()
    except ValueError:
        return 64


def jpeg_bytes(im: Image.Image, quality: int = 90) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _order(pts: np.ndarray) -> np.ndarray:
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], dtype="float32")


def find_card_quad(bgr: np.ndarray) -> np.ndarray | None:
    """배경과 구분되는 가장 큰 사각형 윤곽(명함 경계)을 찾는다."""
    h, w = bgr.shape[:2]
    scale = 800 / max(h, w)
    small = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1 else bgr.copy()
    sc = scale if scale < 1 else 1.0
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    area_total = gray.shape[0] * gray.shape[1]
    best = None
    for edges in (cv2.Canny(gray, 50, 150), cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]):
        edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            area = cv2.contourArea(c)
            if area < area_total * 0.2 or area > area_total * 0.98:
                continue
            approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                if best is None or area > best[0]:
                    best = (area, approx.reshape(4, 2).astype("float32") / sc)
        if best:
            break
    return _order(best[1]) if best else None


def warp(bgr: np.ndarray, quad: np.ndarray) -> np.ndarray:
    tl, tr, br, bl = quad
    wid = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    hei = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    dst = np.array([[0, 0], [wid - 1, 0], [wid - 1, hei - 1], [0, hei - 1]], dtype="float32")
    out = cv2.warpPerspective(bgr, cv2.getPerspectiveTransform(quad, dst), (wid, hei))
    if hei > wid * 1.15:  # 세로로 찍힌 가로 명함은 그대로 둔다(세로형 명함 가능) — 회전은 사용자 조작
        pass
    return out


def deskew_angle(bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    lines = cv2.HoughLinesP(thr, 1, np.pi / 180, threshold=120, minLineLength=max(40, bgr.shape[1] // 8), maxLineGap=10)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(a) < 15:
            angles.append(a)
    return float(np.median(angles)) if angles else 0.0


def rotate(bgr: np.ndarray, angle: float) -> np.ndarray:
    h, w = bgr.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(bgr, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def quality_report(bgr: np.ndarray) -> dict:
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    bright = float(gray.mean())
    warnings = []
    if min(h, w) < 400:
        warnings.append("해상도가 낮습니다(짧은 변 400px 미만). 인식률이 떨어질 수 있습니다")
    if sharp < 50:
        warnings.append("이미지가 흐립니다. 초점을 맞춰 다시 촬영하세요")
    if bright < 60:
        warnings.append("이미지가 너무 어둡습니다")
    elif bright > 250:
        warnings.append("이미지가 너무 밝습니다")
    return {"width": w, "height": h, "sharpness": round(sharp, 1), "brightness": round(bright, 1),
            "low_quality": bool(warnings), "warnings": warnings}


def preprocess(im: Image.Image, auto: bool = True, rotate_deg: int = 0, crop: list[float] | None = None) -> tuple[Image.Image, dict]:
    """반환: (보정 이미지, 처리 내역/품질 정보)"""
    steps = ["EXIF 방향 보정 및 메타데이터 제거"]
    bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
    if rotate_deg % 360:
        k = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[rotate_deg % 360]
        bgr = cv2.rotate(bgr, k)
        steps.append(f"사용자 회전 {rotate_deg % 360}°")
    if crop:
        x, y, cw, ch = [max(0.0, min(1.0, float(v))) for v in crop]
        H, W = bgr.shape[:2]
        x0, y0, x1, y1 = int(x * W), int(y * H), int((x + cw) * W), int((y + ch) * H)
        if x1 - x0 > 20 and y1 - y0 > 20:
            bgr = bgr[y0:y1, x0:x1]
            steps.append("사용자 수동 크롭")
    if auto and not crop:
        quad = find_card_quad(bgr)
        if quad is not None:
            bgr = warp(bgr, quad)
            steps.append("명함 경계 검출 · 원근 보정 · 자동 크롭")
    if auto:
        ang = deskew_angle(bgr)
        if 0.5 < abs(ang) < 15:
            bgr = rotate(bgr, ang)
            steps.append(f"기울기 보정 {ang:+.1f}°")
        bgr = cv2.fastNlMeansDenoisingColored(bgr, None, 3, 3, 7, 21) if max(bgr.shape[:2]) <= 1600 else cv2.medianBlur(bgr, 3)
        steps.append("노이즈 제거")
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
        bgr = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
        steps.append("명암 보정(CLAHE)")
    q = quality_report(bgr)
    q["steps"] = steps
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)), q
