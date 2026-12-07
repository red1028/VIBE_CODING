"""On-screen automatic deadline check: no command line, idempotent, local only."""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import auto_check


class AutoCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(self.tmp.name) / 'bridge.sqlite3'),
                                      'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'})
        env.start(); self.addCleanup(env.stop)

    def test_default_interval_and_validation(self):
        self.assertEqual(auto_check.interval_hours(), 1)
        auto_check.set_interval(24)
        self.assertEqual(auto_check.interval_hours(), 24)
        with self.assertRaises(ValueError):
            auto_check.set_interval(5)

    def test_checks_on_start_then_after_interval_and_never_when_off(self):
        now = datetime(2026, 11, 8, 9, 0)
        self.assertTrue(auto_check.due(now))                       # first run right away
        auto_check.check_now(now)
        self.assertFalse(auto_check.due(now + timedelta(minutes=59)))
        self.assertTrue(auto_check.due(now + timedelta(hours=1)))
        auto_check.set_interval(0)
        self.assertFalse(auto_check.due(now + timedelta(days=3)))
        self.assertIsNone(auto_check.next_run(now))

    def test_check_creates_reminder_once_and_records_state(self):
        from assistant_core import add_task, list_inbox
        add_task('월간 보고 제출', '가상 업무', (date.today() + timedelta(days=3)).isoformat())
        first = auto_check.check_now()
        second = auto_check.check_now()
        self.assertEqual(first['new_reminders'], 1)
        self.assertEqual(second['new_reminders'], 0)              # idempotent
        self.assertEqual(len(list_inbox()), 1)
        self.assertIsNotNone(auto_check.state()['last_run'])

    def test_failure_is_recorded_not_raised(self):
        with patch('assistant_core.run_due', side_effect=OSError('디스크 잠김')):
            self.assertIsNone(auto_check.check_now())
        self.assertIn('디스크 잠김', auto_check.state()['error'])

    def test_background_thread_respects_switch(self):
        self.assertFalse(auto_check.start_background())

    def test_interval_is_chosen_on_screen(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
        app.radio(key='workspace_page').set_value('일정·보고서').run()
        app.radio(key='auto_check_interval').set_value(3).run()
        self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
        self.assertEqual(auto_check.interval_hours(), 3)
        self.assertFalse(any('agent_worker' in c.value for c in app.code))  # no command line on screen


if __name__ == '__main__':
    unittest.main()
