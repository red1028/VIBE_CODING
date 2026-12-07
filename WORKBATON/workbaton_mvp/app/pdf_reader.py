"""Offline Korean/English PDF OCR using the OCR engine bundled in PyMuPDF."""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from threading import Lock

DEFAULT_TESSDATA = Path(__file__).resolve().parents[1] / 'assets' / 'ocr' / 'tessdata'
MAX_PDF_PAGES = 500
MAX_OCR_PAGES = 50
MAX_OCR_PIXELS = 25_000_000
_OCR_LOCK = Lock()


def tessdata_path():
    path = Path(os.getenv('BRIDGE_TESSDATA', str(DEFAULT_TESSDATA))).expanduser().resolve()
    if not all((path / (language + '.traineddata')).is_file() for language in ('kor', 'eng')):
        raise ValueError('한국어·영어 OCR 모델이 없습니다. assets/ocr/tessdata 또는 BRIDGE_TESSDATA 경로를 확인하세요.')
    # Tesseract on Windows cannot load some non-ASCII absolute filenames.
    # Keep cwd unchanged because Streamlit sessions may be running concurrently.
    if os.name == 'nt' and not str(path).isascii():
        try:
            relative = os.path.relpath(path)
        except ValueError:
            relative = ''
        if relative and relative.isascii():
            return relative
        raise ValueError('OCR 모델 경로를 읽을 수 없습니다. 프로젝트 폴더에서 앱을 실행하거나 영문 경로에 모델을 두고 BRIDGE_TESSDATA를 지정하세요.')
    return str(path)


def _dpi_cap(page, wanted):
    area = max(page.rect.width * page.rect.height, 1)
    return min(wanted, int(72 * math.sqrt(MAX_OCR_PIXELS / area)))


def normalize_ocr_text(text):
    """Undo OCR spacing artifacts that break dates: runs of blanks ('12.   5.') and digits split
    by blanks before 월/일 ('1 0 일' -> '10 일'). Letters are never changed."""
    text = re.sub(r'[ \t]{2,}', ' ', text)
    text = re.sub(r'(?<=\d) \.(?=\s|$|[가-힣(])', '.', text)      # '12. 5 . 까지' -> '12. 5. 까지'
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r'(\d) (?=\d ?[월일])', r'\1', text)
    return text


def _ocr(page, language, dpi, full=True):
    textpage = page.get_textpage_ocr(language=language, dpi=dpi, full=full, tessdata=tessdata_path())
    return normalize_ocr_text(page.get_text(textpage=textpage, sort=True))


def hangul_share(text):
    hangul = len(re.findall(r'[가-힣]', text))
    latin = len(re.findall(r'[A-Za-z]', text))
    return hangul / max(hangul + latin, 1)


SUSPICIOUS_LATIN = re.compile(r'(?<=[가-힣])\s?[A-Za-z]{2,}|[A-Za-z]{2,}\s?(?=[가-힣])')
REPEATED = re.compile(r'([가-힣])\1')
# Invented-text patterns of the Korean model (seen with Malgun Gothic on Windows):
LONE_JAMO = re.compile(r'[ㄱ-ㅎㅏ-ㅣ]')                                # '12.ㄴ 5.'
GLUED_AFTER_END = re.compile(r'(?<=[가-힣])[.!?][가-힣]{1,3}\s*$', re.M)  # '제출합니다.호' (not '1. 개요')
LONE_SYLLABLE_LINE = re.compile(r'^\s*[가-힣]{1,2}\s*$', re.M)          # a stray '혼' line
REPEATED_CHUNK = re.compile(r'([가-힣]{2,})\s?\1')                      # '을보고합 을보고합'
NOISE_WEIGHT = 5   # measured: 4~6 never worse than before on tuning and held-out pages; 8 breaks


def _unmatched_brackets(text):
    return sum(abs(text.count(o) - text.count(c)) for o, c in ('()', '[]', '{}')) + text.count('|')


def ocr_noise(text):
    """Count misread signs: Latin glued to Hangul, doubled syllables, lone jamo, syllables glued
    after a sentence end, stray one-syllable lines, repeated chunks and unmatched brackets."""
    return (len(SUSPICIOUS_LATIN.findall(text)) + len(REPEATED.findall(text)) + len(LONE_JAMO.findall(text))
            + len(GLUED_AFTER_END.findall(text)) + len(LONE_SYLLABLE_LINE.findall(text))
            + len(REPEATED_CHUNK.findall(text)) + _unmatched_brackets(text))


def ocr_quality(text):
    """Higher is better: Hangul read, minus misread signs. Counting Hangul alone rewarded
    invented syllables ('11 위월20 2]일…다.호' beat a perfect reading), so each sign of noise
    costs more than the syllables it may add. A low Hangul share is penalized as before."""
    hangul = len(re.findall(r'[가-힣]', text))
    latin = len(re.findall(r'[A-Za-z]', text))
    return hangul - NOISE_WEIGHT * ocr_noise(text) - (latin // 2 if hangul and latin > hangul else 0)


def looks_misread(text):
    hangul = len(re.findall(r'[가-힣]', text))
    return bool(SUSPICIOUS_LATIN.search(text) or REPEATED.search(text)) and hangul > 0


def _preprocessed_page(page, dpi):
    """Grayscale, auto-contrast and sharpen the page image, as a new single-page PDF."""
    import pymupdf as fitz
    from PIL import Image, ImageFilter, ImageOps
    import io
    pixmap = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    image = Image.open(io.BytesIO(pixmap.tobytes('png'))).convert('L')
    image = ImageOps.autocontrast(image, cutoff=1).filter(ImageFilter.SHARPEN)
    buffer = io.BytesIO(); image.save(buffer, format='PNG')
    document = fitz.open()
    target = document.new_page(width=page.rect.width, height=page.rect.height)
    target.insert_image(target.rect, stream=buffer.getvalue())
    return document


def ocr_page_text(page, strategy='current', full=True, korean_dpi=400):
    """OCR one page. 'current': kor+eng ≤300dpi once. 'retry': same, and when the result looks
    misread, again with Korean-first at higher resolution, keeping the better reading.
    'preprocess': grayscale/contrast/sharpen at higher resolution."""
    if strategy == 'preprocess':
        dpi = _dpi_cap(page, 400)
        document = _preprocessed_page(page, dpi)
        try:
            return _ocr(document[0], 'kor+eng', dpi, True)
        finally:
            document.close()
    if strategy == 'korfirst':
        # kor+eng reads English well and tells whether the page is Korean; the English model's
        # glyphs make Hangul misreads, so a Korean page is read again with the Korean model.
        mixed = _ocr(page, 'kor+eng', _dpi_cap(page, 300), full)
        read_nothing = not re.search(r'[가-힣A-Za-z]', mixed)
        if hangul_share(mixed) < 0.3 and not read_nothing:
            return mixed                              # mostly English page
        korean = _ocr(page, 'kor', _dpi_cap(page, korean_dpi), full)
        if read_nothing:
            # No letters (not 'English'): the Korean model may still read it; empty text has no noise.
            return korean if re.search(r'[가-힣A-Za-z]', korean) else mixed
        return korean if ocr_quality(korean) >= ocr_quality(mixed) else mixed
    first = _ocr(page, 'kor+eng', _dpi_cap(page, 300), full)
    if strategy != 'retry' or not looks_misread(first):
        return first
    candidates = [first]
    for language in ('kor+eng', 'kor'):
        candidates.append(_ocr(page, language, _dpi_cap(page, 400), full))
    return max(candidates, key=ocr_quality)


def read_pdf(data):
    import pymupdf as fitz

    blocks = []
    ocr_pages = 0
    with fitz.open(stream=data, filetype='pdf') as document:
        if document.needs_pass:
            raise ValueError('암호가 설정된 PDF입니다. 암호를 해제한 사본을 등록하세요.')
        if len(document) > MAX_PDF_PAGES:
            raise ValueError(f'PDF는 한 번에 {MAX_PDF_PAGES}쪽까지 분석합니다. 문서를 나누어 등록하세요.')
        for number, page in enumerate(document, 1):
            text = page.get_text()
            # A page with a text header and a scanned body also needs partial OCR.
            images = page.get_image_info()
            needs_ocr = bool(images) or (not text.strip() and bool(page.get_drawings()))
            location = f'{number}쪽'
            if needs_ocr:
                ocr_pages += 1
                if ocr_pages > MAX_OCR_PAGES:
                    raise ValueError(f'OCR은 한 번에 {MAX_OCR_PAGES}쪽까지 처리합니다. PDF를 나누어 등록하세요.')
                area = max(page.rect.width * page.rect.height, 1)
                dpi = min(300, int(72 * math.sqrt(MAX_OCR_PIXELS / area)))
                if dpi < 72:
                    raise ValueError(f'{number}쪽 크기가 OCR 처리 한도를 초과합니다.')
                try:
                    with _OCR_LOCK:
                        # Korean-first: measured on scripts/eval_ocr.py (assets/validation/ocr_eval.json),
                        # Korean CER 2.9% -> 0.37% with English pages unchanged.
                        text = ocr_page_text(page, strategy='korfirst', full=not bool(text.strip()))
                except ValueError:
                    raise
                except Exception as exc:
                    raise ValueError(f'{number}쪽 OCR 실패: 모델·이미지 상태를 확인하세요 ({type(exc).__name__}).') from None
                location += ' (OCR · 원문 대조 필요)'
            if text.strip():
                blocks.append((location, text))
    if not blocks:
        raise ValueError('PDF에서 읽을 수 있는 글자를 찾지 못했습니다. 스캔 해상도와 방향을 확인하세요.')
    return blocks
