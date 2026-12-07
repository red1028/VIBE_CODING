import sys,unittest
from datetime import date
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from date_candidates import parse_date_candidates
from engine import Evidence,search_evidence
from assistant_core import extract_candidate_tasks
from work_guide import build_guide


class DateCandidateTests(unittest.TestCase):
    def test_yearless_date_uses_visible_reference_year_without_rolling_forward(self):
        result=parse_date_candidates('교육 자료를 3월 15일까지 제출합니다.',date(2026,11,6))
        self.assertEqual(result[0]['due_date'],'2026-03-15')
        self.assertTrue(result[0]['year_inferred'])
        self.assertIn('확인 필요',result[0]['basis'])
        self.assertEqual(result[0]['recurrence'],'none')

    def test_monthly_and_annual_recurrence_are_distinct(self):
        result=parse_date_candidates('매월 10일까지 월간 보고. 매년 3월 15일 교육.',date(2027,3,1))
        self.assertEqual([x['due_date'] for x in result],['2027-03-10','2027-03-15'])
        self.assertEqual([x['recurrence'] for x in result],['monthly','yearly'])
        self.assertTrue(result[0]['month_inferred'])

    def test_all_dates_are_kept_and_full_dates_are_not_parsed_twice(self):
        result=parse_date_candidates('접수 2026.11.10, 제출 2026년 11월 12일, 발표 3월 15일.',date(2026,11,6))
        self.assertEqual([x['due_date'] for x in result],['2026-11-10','2026-11-12','2026-03-15'])

    def test_invalid_monthly_day_is_not_changed_to_month_end(self):
        result=parse_date_candidates('매월 31일까지 제출.',date(2026,2,1))
        self.assertIsNone(result[0]['due_date'])
        self.assertIn('원문·회차 확인',result[0]['basis'])
        self.assertEqual(parse_date_candidates('2월 29일까지',date(2028,2,1))[0]['due_date'],'2028-02-29')
        self.assertIsNone(parse_date_candidates('2월 29일까지',date(2027,2,1))[0]['due_date'])

    def test_task_and_guide_share_date_assumptions(self):
        ev=[Evidence('a','교육.txt','1행','교육 마감은 3월 15일까지입니다. 매월 10일까지 확인합니다.','일정')]
        tasks=extract_candidate_tasks(ev,reference_date=date(2026,3,1))
        guide=build_guide(ev,today=date(2026,3,1))
        self.assertEqual({x['due_date'] for x in tasks},{x['due'] for x in guide['deadlines']})
        self.assertTrue(all('확인 필요' in x['date_basis'] for x in tasks))
        self.assertTrue(all(x['date_basis'] for x in guide['deadlines']))

    def test_month_question_retrieves_monthly_and_yearless_work(self):
        ev=[Evidence('a','교육.txt','1행','교육 자료는 3월 15일까지 제출합니다.','일정'),
            Evidence('b','보고.txt','1행','매월 10일까지 실적표 제출.','일정'),
            Evidence('c','다른.txt','1행','교육 자료는 4월 20일까지 제출합니다.','일정')]
        hits=search_evidence('2026년 3월에 해야 할 일은?',ev)
        self.assertEqual({e.id for e in hits},{'a','b'})
