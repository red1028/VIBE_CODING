"""Synthetic data only. AI 도우미: the chat fixed on the right of every page."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))


class ChatPanelTests(unittest.TestCase):
    def test_chat_answers_from_the_open_handover_with_sources_and_can_close(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            self.assertTrue(any('전임자 자료를 넣으면' in c.value for c in app.caption))     # empty state, no input yet
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            app.radio(key='ai_mode').set_value('로컬 근거 검색').run()                     # no model needed in tests
            app.chat_input(key='chat_question').set_value('강사 섭외는 누구와 협의하나요?').run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            history = app.session_state['chat_history']
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]['q'], '강사 섭외는 누구와 협의하나요?')
            self.assertTrue(history[0]['a'].strip())
            self.assertTrue(history[0]['sources'])
            self.assertNotIn('E-', history[0]['a'])                                         # readable '근거 N', not raw IDs
            app.button(key='chat_close_button').click().run()
            self.assertFalse(app.session_state['chat_open'])
            app.button(key='chat_open_button').click().run()
            self.assertTrue(app.session_state['chat_open'])
            self.assertEqual(len(app.session_state['chat_history']), 1)                     # history survives closing


class ModelBadgeTests(unittest.TestCase):
    def test_badge_names_the_model_in_use(self):
        import model_store
        import ui
        with patch.object(model_store, 'active_model', return_value=(Path('m/gemma-4-E2B-it-Q4_0.gguf'), 'gemma4', 'Gemma 4 E2B')):
            self.assertEqual(ui.active_model_label(), 'Gemma 4 E2B')
        # a file pinned by the administrator still shows its catalog name
        with patch.object(model_store, 'active_model', return_value=(Path('C:/x/EXAONE-4.0-1.2B-Q4_K_M.gguf'), 'env', 'EXAONE-4.0-1.2B-Q4_K_M.gguf')):
            self.assertEqual(ui.active_model_label(), 'EXAONE 4.0 1.2B')
        with patch.object(model_store, 'active_model', side_effect=OSError):
            self.assertIsNone(ui.active_model_label())                         # never breaks the page


if __name__ == '__main__':
    unittest.main()
