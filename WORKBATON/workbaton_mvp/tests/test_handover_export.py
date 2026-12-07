"""Official-style handover export: one manuscript, three formats, identical masking."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import Evidence, draft
from handover_export import hwpx_status, official_markdown, pii_summary, to_docx, to_hwpx
from export_ui import masked_package

TODAY = date(2026, 11, 7)
CORPUS = [
    Evidence('E-a', '교육계획.docx', '1문단', '교육 결과 보고는 11. 21.까지 총무과에 제출합니다.', '일정'),
    Evidence('E-b', '교육계획.docx', '2문단', '강사 섭외는 김가상 사무관과 협의 중이며 연락처 010-0000-0000', '현안'),
    Evidence('E-c', '구버전.txt', '1행', '교육 예정일은 2026-09-28입니다.', '일정'),
    Evidence('E-d', '예산.xlsx', '2행', '월간 실적 보고 |  |  | 회계과 | 매월 10일까지 회계과에 보고', '일정'),
]
META = {'dept': '가상과', 'scope': '교육 운영', 'giver': '김인계', 'receiver': '이인수', 'witness': '박확인'}
NOTES = [{'question': '[교육] 주의할 점은?', 'answer': '교재 수량을 먼저 확정. 담당 010-0000-0000',
          'author': '김인계', 'updated_at': '2026-11-07T10:00:00'}]


def manuscript(mask_pii=True):
    return official_markdown(draft(CORPUS), CORPUS, notes=NOTES, meta=META, today=TODAY, mask_pii=mask_pii)


class ManuscriptTests(unittest.TestCase):
    def test_official_structure_with_signature_block_and_sources(self):
        text = manuscript()
        for section in ('# 업무 인수인계서', '## 1. 한눈에 보기', '### 가. 월별 할 일', '### 나. 협의할 사람·부서',
                        '### 다. 진행 중인 현안·미결 사항', '## 2. 인수인계 내용 (인계자 검토본)',
                        '## 3. 인계자 보충 설명', '## 4. 관련 자료 목록', '## 5. 인수인계 확인'):
            self.assertIn(section, text)
        self.assertIn('| 인계자 | 가상과 | 김인계 |   |', text)   # signature cell left blank
        self.assertIn('하고자 함', text)
        self.assertIn('E-a', text)

    def test_upcoming_and_past_dates_are_separated_and_monthly_listed_once(self):
        text = manuscript()
        upcoming = text.split('### 나.')[0]
        self.assertIn('2026. 11. 21.', upcoming)
        self.assertIn('이전 일정 1건', upcoming)
        self.assertLess(upcoming.index('2026. 11. 21.'), upcoming.index('이전 일정'))
        self.assertGreater(upcoming.index('2026. 9. 28.'), upcoming.index('이전 일정'))
        self.assertEqual(sum(line.startswith('| 매월 10일 |') for line in upcoming.splitlines()), 1)

    def test_table_cells_drop_empty_spreadsheet_cells_and_escape_pipes(self):
        row = next(line for line in manuscript().splitlines() if '매월 10일' in line and line.startswith('|'))
        self.assertNotIn('／ ／', row)
        self.assertEqual(row.count('|'), 5)          # 4 columns -> 5 separators, no stray pipes

    def test_masking_is_applied_once_for_every_format(self):
        self.assertEqual(pii_summary(CORPUS), {'휴대전화번호': 1})
        masked, raw = manuscript(True), manuscript(False)
        self.assertNotIn('0000-0000', masked)
        self.assertIn('010-0000-0000', raw)
        document = zipfile.ZipFile(io.BytesIO(to_docx(masked))).read('word/document.xml').decode('utf-8')
        self.assertNotIn('0000-0000', document)
        self.assertIn('업무 인수인계서', document)
        self.assertIn('w:tblBorders', document)       # real form borders, not style-dependent

    def test_package_masking(self):
        payload = {'report': '담당 010-0000-0000', 'evidences': [{'id': 'x', 'text': '010-0000-0000'}],
                   'predecessor_notes': [{'answer': 'a.kim@korea.kr'}], 'predecessor_note_history': []}
        clean = masked_package(payload, True)
        self.assertNotIn('0000-0000', json.dumps(clean, ensure_ascii=False))
        self.assertNotIn('a.kim@', json.dumps(clean, ensure_ascii=False))
        self.assertIs(masked_package(payload, False), payload)


@unittest.skipUnless(hwpx_status()[0], 'kordoc bundle not prepared on this machine')
class HwpxTests(unittest.TestCase):
    def test_hwpx_is_valid_zip_and_reads_back_with_masked_content(self):
        data, warnings = to_hwpx(manuscript())
        self.assertEqual(warnings, [])
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.read('mimetype').decode(), 'application/hwp+zip')
            body = ''.join(archive.read(n).decode('utf-8', 'ignore') for n in archive.namelist() if n.startswith('Contents/section'))
        self.assertIn('업무 인수인계서', body)
        self.assertIn('김인계', body)
        self.assertNotIn('0000-0000', body)
        # Independent round trip through the reader used for imports.
        from kordoc_reader import read_kordoc
        with patch.dict(os.environ, {'BRIDGE_HANGUL_READER': 'kordoc'}):
            text = ' '.join(t for _, t in read_kordoc(data, '.hwpx'))
        self.assertIn('인수인계 확인', text)

    def test_writer_failure_is_reported_not_raised_raw(self):
        with patch('handover_export.subprocess.run', side_effect=OSError('boom')):
            with self.assertRaisesRegex(ValueError, 'DOCX로 내려받아'):
                to_hwpx('# 제목')


class MockDataTests(unittest.TestCase):
    def test_demo_zip_imports_only_work_documents_not_the_guide(self):
        from demo import demo_zip, sample_documents
        from engine import SUPPORTED, extract
        archive = zipfile.ZipFile(io.BytesIO(demo_zip(TODAY)))
        names = [e.filename for e in archive.infolist()]
        self.assertIn('해빈살려_모의데이터/읽어주세요.html', names)
        importable = [(n, archive.read(n)) for n in names if Path(n).suffix.lower() in SUPPORTED]
        self.assertEqual(len(importable), len(sample_documents(TODAY)))
        self.assertEqual(len(extract(importable)[0]), len(extract(sample_documents(TODAY))[0]))
        self.assertIn('가상', archive.read('해빈살려_모의데이터/읽어주세요.html').decode('utf-8'))

    def test_export_script_writes_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '모의데이터'
            subprocess.run([sys.executable, str(ROOT / 'scripts/export_demo_data.py'), str(target)], check=True,
                           capture_output=True)
            # the mixed-format folder from the demo video: 11 files in 5 sub-folders plus the readme
            files = [p for p in target.rglob('*') if p.is_file()]
            self.assertTrue((target / '읽어주세요.txt').is_file())
            self.assertEqual(len([p for p in files if p.name != '읽어주세요.txt']), 11)
            self.assertEqual(len([p for p in target.iterdir() if p.is_dir()]), 5)
            suffixes = {p.suffix.lower() for p in files}
            self.assertTrue({'.hwp', '.hwpx', '.pdf', '.xlsx', '.docx', '.eml'} <= suffixes)


class ExportScreenTests(unittest.TestCase):
    def test_demo_export_offers_all_formats_and_hwpx_after_build(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            app.radio(key='export_format').set_value('DOCX').run()
            self.assertIn('인수인계서 내려받기 (DOCX)', {b.label for b in app.get('download_button')})
            self.assertTrue(any('휴대전화번호' in c.value for c in app.caption))
            if hwpx_status()[0]:
                app.radio(key='export_format').set_value('HWPX').run()
                app.button(key='export_hwpx_make').click().run()
                self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
                self.assertIn('인수인계서 내려받기 (HWPX)', {b.label for b in app.get('download_button')})


if __name__ == '__main__':
    unittest.main()


class ReadableSourceTests(unittest.TestCase):
    def test_export_shows_file_and_location_and_keeps_ids_only_in_the_appendix(self):
        import re
        from demo import sample_documents
        from engine import extract
        evidence, _ = extract(sample_documents(TODAY))
        text = official_markdown(draft(evidence), evidence, today=TODAY)
        body, appendix = text.split('## 6. 출처 번호 대조표')
        self.assertEqual(re.findall(r'E-[0-9a-f]{12}', body), [])           # no codes for readers
        self.assertIn('(출처: 체험용_월간보고.txt · 2행)', body)
        self.assertIn('| 출처 |', body)
        self.assertGreater(len(re.findall(r'E-[0-9a-f]{12}', appendix)), 10)   # still traceable
