import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from assistant_core import connect, add_task, run_due, list_inbox, list_reports, approve_report, extract_candidate_tasks
from engine import Evidence

class TestAssistant(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'state.db'
    def tearDown(self):self.tmp.cleanup()
    def test_reminder_and_deduplicate(self):
        add_task('연간 업무 보고','전년도 실적 확인',date(2026,10,20),'yearly',db=self.db)
        a=run_due(date(2026,10,16),db=self.db)
        b=run_due(date(2026,10,16),db=self.db)
        self.assertEqual(a['new_reminders'],1)
        self.assertEqual(b['new_reminders'],0)
        self.assertEqual(len(list_inbox(self.db)),1)
    def test_report_and_approval(self):
        add_task('월별 보고','매월 실적 검증',date(2026,10,16),'monthly',db=self.db)
        a=run_due(date(2026,10,16),db=self.db)
        b=run_due(date(2026,10,16),db=self.db)
        self.assertEqual(a['new_drafts'],1)
        self.assertEqual(b['new_drafts'],0)
        report=list_reports(self.db)[0]
        self.assertIn('검토 전',report['body'])
        approve_report(report['id'],'시연 담당자',self.db)
        self.assertEqual(list_reports(self.db)[0]['status'],'approved')
    def test_suggestion_is_not_auto_saved(self):
        ev=[Evidence('E-demo','report.txt','3행','매년 10월 20일 연간업무 보고서를 작성하고 검토','일정')]
        self.assertEqual(len(extract_candidate_tasks(ev)),1)
        c=connect(self.db)
        self.assertEqual(c.execute('SELECT count(*) FROM tasks').fetchone()[0],0)
        c.close()

if __name__=='__main__':unittest.main()
