"""Korean scan OCR evaluation on synthetic official-document sentences (no real data).

Usage:  python scripts/eval_ocr.py [--configs current,kor300,...] [--json out.json]
Builds image-only PDFs from known sentences (two scan resolutions, available Korean fonts),
runs OCR settings, and reports character error rate (CER), exact date recovery, keyword
recall and time. Used to choose OCR settings without overfitting to one test sentence.
"""
from __future__ import annotations
import argparse
from datetime import date
import io
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

SENTENCES = [
    ('11월 20일까지 연간 업무 계획을 제출합니다.', ['2026-11-20'], ['연간', '업무', '계획', '제출']),
    ('교육 결과 보고는 12. 5.까지 총무과에 제출합니다.', ['2026-12-05'], ['교육', '결과', '총무과']),
    ('강사료 1,200,000원은 회계과 확인 후 지급합니다.', [], ['강사료', '회계과', '지급']),
    ('2026. 3. 15.(일) 신규 임용자 교육을 시행합니다.', ['2026-03-15'], ['신규', '임용자', '교육', '시행']),
    ('매월 10일까지 예산 집행 실적을 보고합니다.', ['monthly:10'], ['예산', '집행', '실적', '보고']),
    ('담당: 운영지원과 김가상 주무관 (내선 1234)', [], ['운영지원과', '주무관', '담당']),
    ('붙임 1. 교육 운영 계획(안) 1부.', [], ['붙임', '교육', '운영', '계획']),
    ('물품 구매 요청서는 결재 후 발주합니다.', [], ['물품', '구매', '요청서', '결재', '발주']),
    ('2026년 4월 30일 상반기 실적 점검 회의를 개최합니다.', ['2026-04-30'], ['상반기', '실적', '점검', '회의']),
    ('미결 사항: 교재 인쇄 수량 미정, 장소 협의 중.', [], ['미결', '교재', '인쇄', '수량', '협의']),
    ('보안 서약서는 9월 1일까지 인사과에 제출하세요.', ['2026-09-01'], ['보안', '서약서', '인사과', '제출']),
    ('관련: 행정안전부 정보화담당관-2345(2026. 10. 2.)', ['2026-10-02'], ['행정안전부', '정보화담당관', '관련']),
]

CONFIGS = {
    'current':  dict(language='kor+eng', dpi=300),
    'kor300':   dict(language='kor', dpi=300),
    'koreng400': dict(language='kor+eng', dpi=400),
    'kor400':   dict(language='kor', dpi=400),
    'retry':    dict(strategy='retry'),        # kor+eng 300; if it looks wrong, kor 400 and pick better
    'pre400':   dict(strategy='preprocess'),   # grayscale + contrast + 400dpi, kor+eng
    'korfirst300': dict(strategy='korfirst', korean_dpi=300),  # kor+eng detects language; Korean pages re-read with kor
    'korfirst': dict(strategy='korfirst', korean_dpi=400),     # same, Korean re-read at 400dpi
}
SIZES = (13, 22)          # body text and large headings/forms

ENGLISH = [
    ('Submit the annual report by November 20, 2026.', ['2026-11-20'], ['Submit', 'annual', 'report', 'November']),
    ('Contact the IT help desk for VPN access requests.', [], ['Contact', 'help', 'desk', 'VPN', 'access']),
    ('Budget review meeting on 2026-12-05 at 10:00.', ['2026-12-05'], ['Budget', 'review', 'meeting']),
    ('Attach the signed form and the PDF summary.', [], ['Attach', 'signed', 'form', 'PDF', 'summary']),
]


def fonts():
    found = [('builtin-korea', None)]
    for path in ('/System/Library/Fonts/AppleSDGothicNeo.ttc', 'C:/Windows/Fonts/malgun.ttf',
                 '/usr/share/fonts/truetype/nanum/NanumGothic.ttf'):
        if Path(path).is_file():
            found.append((Path(path).stem, path))
    return found


def scanned_pdf(lines, font_path, scan_dpi, size=13):
    """Text page rendered to an image at scanner resolution, then wrapped as an image-only PDF."""
    import pymupdf
    source = pymupdf.open()
    width, height = (595, 842) if size <= 14 else (1190, 842)   # large text on a wide page, no clipping
    page = source.new_page(width=width, height=height)
    fontname = 'korea'
    if font_path:
        page.insert_font(fontname='f', fontfile=font_path)
        fontname = 'f'
    y = 80
    for line in lines:
        page.insert_text((50, y), line, fontsize=size, fontname=fontname)
        y += int(size * 2.4)
    image = page.get_pixmap(dpi=scan_dpi, colorspace=pymupdf.csGRAY).tobytes('png')
    result = pymupdf.open()
    target = result.new_page(width=width, height=height)
    target.insert_image(target.rect, stream=image)
    data = result.tobytes()
    result.close(); source.close()
    return data


def ocr_text(data, config):
    """Run one OCR configuration on page 1 of an image-only PDF."""
    import pymupdf
    from pdf_reader import ocr_page_text, tessdata_path
    with pymupdf.open(stream=data, filetype='pdf') as document:
        page = document[0]
        strategy = config.get('strategy')
        if strategy:
            return ocr_page_text(page, strategy=strategy, **({'korean_dpi': config['korean_dpi']} if 'korean_dpi' in config else {}))
        from pdf_reader import normalize_ocr_text
        textpage = page.get_textpage_ocr(language=config['language'], dpi=config['dpi'], full=True,
                                         tessdata=tessdata_path())
        return normalize_ocr_text(page.get_text(textpage=textpage, sort=True))


def cer(truth, guess):
    a, b = re.sub(r'\s+', '', truth), re.sub(r'\s+', '', guess)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1] / max(len(a), 1)


def dates_found(text):
    from date_candidates import parse_date_candidates
    out = set()
    for c in parse_date_candidates(text, reference_date=date(2026, 11, 8)):
        out.add(f'monthly:{c["day"]}' if c['recurrence'] == 'monthly' else c['due_date'])
    return out


def evaluate(names):
    pages = [SENTENCES[i:i + 6] for i in range(0, len(SENTENCES), 6)] + [ENGLISH]
    results = {}
    for name in names:
        config = CONFIGS[name]
        stats = dict(cer=[], cer_en=[], dates_ok=0, dates_total=0, words_ok=0, words_total=0, en_ok=0, en_total=0, seconds=0.0, cases=0)
        for font_name, font_path in fonts():
            for scan_dpi, size in [(d, z) for d in (150, 200) for z in SIZES]:
                for group in pages:
                    data = scanned_pdf([s for s, _, _ in group], font_path, scan_dpi, size)
                    started = time.monotonic()
                    text = ocr_text(data, config)
                    stats['seconds'] += time.monotonic() - started
                    stats['cases'] += 1
                    compact = re.sub(r'\s+', '', text)
                    english = group is ENGLISH
                    stats['cer_en' if english else 'cer'].append(cer('\n'.join(s for s, _, _ in group), text))
                    found = dates_found(text)
                    for _, expected_dates, words in group:
                        stats['dates_total'] += len(expected_dates)
                        stats['dates_ok'] += sum(d in found for d in expected_dates)
                        stats['en_total' if english else 'words_total'] += len(words)
                        stats['en_ok' if english else 'words_ok'] += sum(w in compact for w in words)
        results[name] = {
            'cer_mean': round(sum(stats['cer']) / len(stats['cer']), 4),
            'cer_worst': round(max(stats['cer']), 4),
            'dates': f'{stats["dates_ok"]}/{stats["dates_total"]}',
            'keywords': f'{stats["words_ok"]}/{stats["words_total"]}',
            'english_cer': round(sum(stats['cer_en']) / max(len(stats['cer_en']), 1), 4),
            'english_keywords': f'{stats["en_ok"]}/{stats["en_total"]}',
            'seconds_per_page': round(stats['seconds'] / stats['cases'], 2),
            'pages': stats['cases'],
        }
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--configs', default=','.join(CONFIGS))
    parser.add_argument('--json')
    args = parser.parse_args()
    result = {'fonts': [f for f, _ in fonts()], 'scan_dpi': [150, 200], 'font_sizes': list(SIZES), 'sentences': len(SENTENCES), 'english_sentences': len(ENGLISH),
              'results': evaluate(args.configs.split(','))}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
