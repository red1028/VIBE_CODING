"""Predecessor PC -> package -> successor PC: continue the same handover (synthetic data)."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import extract, draft
from demo import sample_documents, DEMO_SCOPE
from handover_scope import suggest_scope, selected_evidences
from handover_package import build_package, load_package, continue_on_this_pc


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.evidences, _ = extract(sample_documents(date(2026, 11, 8)))
        self.scope = suggest_scope(self.evidences, **DEMO_SCOPE)
        self.notes = [{'question_id': 'q1', 'question': '[교육] 주의할 점?', 'answer': '처음 답', 'author': '김인계', 'updated_at': '2026-11-07T09:00:00'},
                      {'question_id': 'q1', 'question': '[교육] 주의할 점?', 'answer': '고친 답', 'author': '김인계', 'updated_at': '2026-11-07T10:00:00'}]
        self.report = draft(selected_evidences(self.evidences, self.scope)) + '\n\n전임자가 직접 쓴 문장'

    def package_bytes(self, **override):
        package = build_package(self.report, self.evidences, self.scope, True, self.notes[-1:], self.notes)
        package.update(override)
        return json.dumps(package, ensure_ascii=False).encode('utf-8')

    def test_successor_pc_continues_the_same_handover(self):
        from assistant_core import load_handover, list_guide_notes
        from work_guide import context_key
        with tempfile.TemporaryDirectory() as successor_pc:
            db = Path(successor_pc) / 'bridge.sqlite3'
            package = load_package(self.package_bytes())
            updates = continue_on_this_pc(package, db=db)
            saved = load_handover(db)
            self.assertEqual(saved['report'], self.report)                       # the reviewed text, as is
            self.assertEqual([e.id for e in saved['evidences']], [e.id for e in self.evidences])
            self.assertEqual(saved['scope_review'], self.scope)
            self.assertTrue(saved['approved'])
            key = context_key(selected_evidences(saved['evidences'], saved['scope_review']))
            self.assertEqual(list_guide_notes(key, db)[0]['answer'], '고친 답')    # latest note shown
            self.assertEqual(len(list_guide_notes(key, db, history=True)), 2)     # history kept
            continue_on_this_pc(package, db=db)                                   # importing twice
            self.assertEqual(len(list_guide_notes(key, db, history=True)), 2)
            self.assertEqual(updates['classification_method'], '패키지에서 불러옴')

    def test_invalid_packages_are_rejected_in_plain_korean(self):
        with self.assertRaisesRegex(ValueError, '패키지'):
            load_package(b'not json')
        with self.assertRaisesRegex(ValueError, '형식'):
            load_package(json.dumps({'hello': 1}).encode())
        with self.assertRaisesRegex(ValueError, '새 버전'):
            load_package(self.package_bytes(version=99))
        duplicated = json.loads(self.package_bytes())
        duplicated['evidences'].append(dict(duplicated['evidences'][0], text='같은 번호, 다른 내용'))
        with self.assertRaisesRegex(ValueError, '같은 근거 번호'):
            load_package(json.dumps(duplicated, ensure_ascii=False).encode())

    def test_wrong_field_types_are_plain_korean_errors(self):
        """Codex review 3: wrong JSON types raised TypeError instead of a message."""
        cases = {'version': ['1', 1.5, True, None], 'format': [123],
                 'predecessor_notes': [123, 'text', {'a': 1}], 'predecessor_note_history': [123],
                 'approved': ['yes', 1]}
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError) as caught:
                        load_package(self.package_bytes(**{field: value}))
                    self.assertRegex(str(caught.exception), '[가-힣]')
        for value in ('선별', 123, [1, 2]):                     # a broken selection is dropped with a warning
            with self.subTest(scope_review=value):
                package = load_package(self.package_bytes(scope_review=value))
                self.assertIsNone(package['scope_review']); self.assertIn('선별 없이', package['scope_warning'])

    def test_failed_import_keeps_the_open_handover(self):
        from assistant_core import load_handover, save_handover
        with tempfile.TemporaryDirectory() as pc:
            db = Path(pc) / 'bridge.sqlite3'
            save_handover('지금 열려 있는 인수인계서', self.evidences[:1], db=db)
            with self.assertRaises(ValueError):
                continue_on_this_pc(load_package(self.package_bytes(predecessor_notes=123)), db=db)
            self.assertEqual(load_handover(db)['report'], '지금 열려 있는 인수인계서')

    def test_older_export_without_format_and_mismatched_scope(self):
        old = json.loads(self.package_bytes())
        old.pop('format'); old.pop('version')
        old['scope_review'] = {'version': 1, 'items': []}
        package = load_package(json.dumps(old, ensure_ascii=False).encode())
        self.assertIsNone(package['scope_review'])
        self.assertIn('선별 없이', package['scope_warning'])

    def test_masked_package_is_recognized(self):
        from export_ui import masked_package
        masked = masked_package(json.loads(self.package_bytes()), True)
        self.assertTrue(load_package(json.dumps(masked, ensure_ascii=False).encode())['masked'])

    def test_import_option_is_on_screen(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'BRIDGE_DB_PATH': str(Path(tmp) / 'u.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            app.radio(key='workspace_page').set_value('자료 가져오기').run()
            app.radio(key='ingest_mode').set_value('인수인계 패키지').run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            self.assertTrue(next(b for b in app.button if b.label == '패키지 불러와 이어서 작업하기').disabled)


if __name__ == '__main__':
    unittest.main()
