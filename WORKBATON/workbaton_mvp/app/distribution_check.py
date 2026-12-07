"""Exercise the actual distributable with isolated, synthetic data only."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys
import tempfile
import time
import traceback


def run_checks(output):
    resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    # Match launch.main(): OCR uses a local relative assets path on Windows.
    os.chdir(resources)
    result = {'frozen': bool(getattr(sys, 'frozen', False)), 'platform': platform.platform(),
              'python': sys.version, 'synthetic_only': True, 'check_revision': 'r1-resource-cwd', 'checks': {}}
    checks = result['checks']
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix='bridge-distribution-check-') as temporary:
            root = Path(temporary)
            os.environ['BRIDGE_DB_PATH'] = str(root / 'bridge.sqlite3')
            os.environ['BRIDGE_INDEX_DB_PATH'] = str(root / 'file_index.sqlite3')
            with closing(sqlite3.connect(':memory:')) as con:
                con.execute("CREATE VIRTUAL TABLE docs USING fts5(body, tokenize='trigram')")
                con.execute("INSERT INTO docs VALUES('합성자료인수인계')")
                assert con.execute("SELECT count(*) FROM docs WHERE docs MATCH '인수인계'").fetchone()[0] == 1
            checks['sqlite_fts5_trigram'] = True

            from engine import Evidence, extract, draft, export_docx
            from docx import Document
            from openpyxl import Workbook
            sample = '월간 보고서 제출 마감일은 2026년 11월 12일입니다. 담당자는 김테스트입니다.'
            document = Document(); document.add_paragraph(sample)
            docx = io.BytesIO(); document.save(docx)
            workbook = Workbook(); workbook.active['A1'] = sample
            xlsx = io.BytesIO(); workbook.save(xlsx); workbook.close()
            evidences, logs = extract([('synthetic.txt', sample.encode('utf-8')),
                                      ('synthetic.docx', docx.getvalue()), ('synthetic.xlsx', xlsx.getvalue())])
            assert len({item.filename for item in evidences}) == 3, logs
            checks['txt_docx_xlsx'] = True
            body = draft(evidences)
            assert Document(io.BytesIO(export_docx(body))).paragraphs
            checks['docx_export'] = True
            from assistant_core import save_handover, load_handover
            save_handover(body, evidences, approved=True)
            restored = load_handover()
            assert restored['report'] == body and restored['approved']
            checks['save_restore'] = True

            import pymupdf as fitz
            from pdf_reader import read_pdf
            for korean in (False, True):
                with fitz.open() as source, fitz.open() as scanned:
                    page = source.new_page(width=600, height=220)
                    text = '11월 20일까지 연간 업무 계획을 제출합니다.' if korean else 'Submit annual report by November 20.'
                    font = 'helv'
                    if korean:
                        page.insert_font(fontname='check_korean', fontfile=str(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/malgun.ttf'))
                        font = 'check_korean'
                    page.insert_text((30, 80), text, fontsize=22, fontname=font)
                    image = page.get_pixmap(dpi=200).tobytes('png')
                    target = scanned.new_page(width=600, height=220)
                    target.insert_image(target.rect, stream=image)
                    blocks = read_pdf(scanned.tobytes())
                    extracted = ''.join(''.join(text for _, text in blocks).split())
                    assert ('계획' in extracted and '11월20일' in extracted) if korean else 'November' in extracted
            checks['english_korean_ocr'] = True

            from tkinter import Tk
            window = Tk(); window.withdraw(); window.update(); window.destroy()
            checks['folder_dialog_runtime'] = True

            from streamlit.testing.v1 import AppTest
            resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
            app = AppTest.from_file(str(resources / 'app/main.py'), default_timeout=30).run()
            assert not app.exception, [item.message for item in app.exception]
            # The start page must show the bundled model (wording changed in v6; the file name did not).
            model_file = json.loads((resources / 'assets/ai/manifest.json').read_text(encoding='utf-8'))['model']['filename']
            assert any(model_file in item.value for item in app.caption), [item.value for item in app.caption]
            for page in ('자료 가져오기', '인수인계서 확인', '일정·보고서', '내 PC 파일 찾기'):
                app.radio(key='workspace_page').set_value(page).run()
                assert not app.exception, [item.message for item in app.exception]
            checks['frozen_ui_pages'] = True

            import model_store                       # the package has no model: users get a pinned one
            catalog = model_store.catalog()
            assert {'gemma4', 'hyperclovax', 'exaone'} <= set(catalog) and all(e['url'].startswith('https://') for e in catalog.values())
            checks['model_catalog'] = True

            from local_ai import LocalAI, local_answer, classify_evidences, release_model
            from resident_ai import ENGINE, inference_stats
            evidence = Evidence('E-distribution', 'synthetic.txt', '1행', sample, '기타')
            try:
                config = LocalAI.bundled()
                answer, hits = local_answer('월간 보고서 마감일은 언제인가요?', [evidence], config)
                assert '12' in answer and '[E-distribution]' in answer and hits
                result['inference'] = inference_stats()
                assert classify_evidences([evidence], config)[0].category == '일정'
                checks['frozen_ai_answer_classification'] = True
            finally:
                release_model()
            assert not ENGINE.status()['running']
            checks['engine_stopped'] = True
        result['passed'] = True
    except Exception:
        result['passed'] = False
        result['error'] = traceback.format_exc()
    result['elapsed_seconds'] = round(time.monotonic() - started, 3)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'checks': checks}, ensure_ascii=True), flush=True)
    return 0 if result['passed'] else 1
