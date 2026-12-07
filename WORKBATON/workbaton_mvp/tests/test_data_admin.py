"""Starting over: new handover / full reset while the app runs (synthetic data, temp folders)."""
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

SECRET = '비밀문장ZQXJ가상연락처'          # a distinctive sentence that must disappear from the DB files


class DataAdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.data = base / 'data'
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(self.data / 'bridge.sqlite3')})
        env.start(); self.addCleanup(env.stop)
        os.environ.pop('BRIDGE_INDEX_DB_PATH', None)
        from engine import extract
        from assistant_core import save_handover, save_knowledge, add_task, save_guide_note
        from file_index import scan_folder, index_contents
        ev, _ = extract([('보고.txt', f'11월 20일까지 회계과에 보고서를 제출한다. {SECRET}'.encode('utf-8'))])
        save_handover(f'# 인수인계서\n- {SECRET}', ev)
        save_knowledge(ev)
        save_guide_note('ctx', 'q1', '주의할 점?', f'답: {SECRET}', '김인계')
        add_task('월간 보고', SECRET, date(2026, 11, 20))
        folder = base / 'work'; folder.mkdir()
        (folder / '메모.txt').write_text(f'회의 메모 {SECRET}', encoding='utf-8')
        scan_folder(folder); index_contents(folder)
        (self.data / 'org_settings.json').write_text('{"org": "가상기관"}', encoding='utf-8')
        (self.data / 'models').mkdir(); (self.data / 'models' / 'kept.gguf').write_bytes(b'GGUF model')
        import data_admin
        self.admin = data_admin

    def counts(self):
        return dict(self.admin.summary())

    def test_summary_shows_what_is_stored(self):
        c = self.counts()
        self.assertEqual(c['저장한 인수인계서'], 1)
        self.assertGreaterEqual(c['보관한 자료 근거'], 1)
        self.assertEqual(c['내 PC 파일 찾기 색인 파일'], 1)

    def test_new_handover_keeps_materials_and_schedules(self):
        saved = self.admin.start_new_handover()
        c = self.counts()
        self.assertEqual((c['저장한 인수인계서'], c['전임자 보충 설명(이력 포함)']), (0, 0))
        self.assertGreaterEqual(c['보관한 자료 근거'], 1)
        self.assertEqual(c['업무 일정'], 1)
        self.assertEqual(c['내 PC 파일 찾기 색인 파일'], 1)
        self.assertTrue((saved / 'bridge.sqlite3').is_file())                # backup taken first

    def test_full_reset_removes_everything_but_settings_and_models(self):
        from file_index import search_files
        saved = self.admin.reset_all()
        self.assertTrue(all(count == 0 for count in self.counts().values()), self.counts())
        self.assertEqual(search_files('회의 메모'), [])                      # full-text index emptied too
        self.assertTrue((self.data / 'org_settings.json').is_file())
        self.assertTrue((self.data / 'models' / 'kept.gguf').is_file())
        self.assertTrue((saved / 'bridge.sqlite3').is_file() and (saved / 'file_index.sqlite3').is_file())

    def test_removed_text_is_not_left_in_the_database_files(self):
        self.admin.reset_all(keep_backup=False)
        for path in self.data.glob('*.sqlite3*'):
            self.assertNotIn(SECRET.encode('utf-8'), path.read_bytes(), path.name)
        self.assertFalse((self.data / 'backups').exists())                   # no backup when asked not to

    def test_reset_refused_while_indexing(self):
        with patch.object(self.admin, '_index_busy', return_value=True):
            with self.assertRaisesRegex(ValueError, '색인'):
                self.admin.reset_all()
        self.assertEqual(self.counts()['저장한 인수인계서'], 1)               # nothing deleted

    def test_dialog_opens_with_counts_and_guarded_buttons(self):
        """AppTest cannot keep a dialog open across two interactions; the click-through is checked in a browser."""
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ, {'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            self.assertTrue(app.session_state['report'])                     # saved handover reopened
            next(b for b in app.button if b.key == 'open_data_dialog').click().run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            buttons = {b.key: b for b in app.button}
            self.assertTrue(buttons['data_reset'].disabled)                  # needs the typed word
            self.assertTrue(buttons['data_new'].disabled)                    # needs the agreement box
            self.assertTrue(any('저장한 인수인계서' in str(df.value) for df in app.dataframe))

    def test_clearing_the_screen_after_reset(self):
        state = {'report': '본문', 'evidences': [1], 'approved': True, 'editor': 'x', 'editor_view': 'x', 'demo_session': True}
        self.admin.clear_session(state)
        self.assertEqual((state['report'], state['evidences'], state['approved']), ('', [], False))
        self.assertNotIn('editor', state); self.assertNotIn('demo_session', state)


if __name__ == '__main__':
    unittest.main()
