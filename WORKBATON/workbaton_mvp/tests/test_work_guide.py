"""Synthetic evidence only. Test grounded advice and isolated predecessor notes."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from engine import Evidence
from handover_scope import suggest_scope
from work_guide import build_guide, guide_markdown
from assistant_core import save_guide_note, list_guide_notes


class WorkGuideTests(unittest.TestCase):
    def corpus(self):
        return [Evidence('a','교육.txt','1행','교육 자료 마감은 2026-11-13입니다.','일정'),
                Evidence('b','교육.txt','2행','교육 처리 절차: 명단 확인 → 안내 발송.','절차'),
                Evidence('c','여행.txt','1행','개인여행 예약 기한은 2026-11-10입니다.','일정')]

    def test_scope_limits_cards_deadlines_and_questions(self):
        ev = self.corpus(); scope = suggest_scope(ev, '교육 업무', '교육', '개인여행')
        guide = build_guide(ev, scope, date(2026,11,6))
        self.assertEqual(guide['included_count'],2)
        self.assertEqual([c['title'] for c in guide['cards']],['교육'])
        self.assertEqual([d['evidence'].id for d in guide['deadlines']],['a'])
        self.assertEqual(guide['deadlines'][0]['status'],'7일 이내 날짜 후보')
        self.assertNotIn('개인여행',guide_markdown(guide))
        self.assertTrue(any('제출처' in q['question'] for q in guide['questions']))
        self.assertTrue(any('주의' in q['question'] for q in guide['questions']))
        self.assertFalse(any('실제 처리 순서' in q['question'] for q in guide['questions']))

    def test_past_dates_are_not_claimed_to_be_overdue_or_unfinished(self):
        guide=build_guide(self.corpus(),today=date(2026,11,15))
        self.assertTrue(all(d['status']=='기한 경과 · 처리 여부 확인' for d in guide['deadlines']))
        self.assertTrue(all('지연' not in d['status'] for d in guide['deadlines']))

    def test_creation_dates_and_undated_notes_do_not_become_scheduled_work(self):
        ev=[Evidence('a','교육.txt','1행','교육 문서 작성일 2026-11-10.','기타'),
            Evidence('b','교육.txt','2행','교육 일정은 다음 달 확인해야 합니다.','일정')]
        self.assertEqual(build_guide(ev,today=date(2026,11,6))['deadlines'],[])

    def test_reference_materials_do_not_generate_current_actions(self):
        ev=[Evidence('a','교육.txt','1행','교육 참고용 자료의 마감은 2026-11-10입니다.','일정')]
        scope=suggest_scope(ev,'교육','교육')
        scope['items'][0].update(bucket='참고자료',include=True)
        guide=build_guide(ev,scope,date(2026,11,6))
        self.assertEqual(guide['deadlines'],[])
        self.assertEqual(guide['cards'][0]['fields']['일정'],[])
        self.assertEqual(len(guide['cards'][0]['references']),1)

    def test_context_changes_when_included_source_content_changes(self):
        ev=self.corpus(); initial=build_guide(ev)['context_key']
        self.assertEqual(initial,build_guide(list(reversed(ev)))['context_key'])
        changed=[Evidence(e.id,e.filename,e.location,e.text+' 수정',e.category) for e in ev]
        self.assertNotEqual(initial,build_guide(changed)['context_key'])
        self.assertNotEqual(initial,build_guide(ev[:1])['context_key'])

    def test_empty_headers_and_unknown_contacts_do_not_hide_missing_questions(self):
        ev=[Evidence('header','표.hwpx','표 1행','1열: 업무 | 2열: 담당 | 3열: 마감','기타'),
            Evidence('a','교육.txt','1행','교육 담당자: 미정. 교육 일정: 확인 필요.','담당')]
        guide=build_guide(ev,today=date(2026,11,6))
        self.assertEqual(len(guide['cards']),1)
        self.assertEqual(guide['cards'][0]['fields']['담당·협의'],[])
        self.assertTrue(any('실무 담당자' in q['question'] for q in guide['questions']))

    def test_topic_in_sentence_and_file_keeps_monthly_report_together(self):
        ev=[Evidence('a','월간보고.txt','1행','가상 업무자료입니다.','기타'),
            Evidence('b','월간보고.txt','2행','월간 보고서 마감은 2026-11-13입니다. 예산 자료를 첨부합니다.','일정'),
            Evidence('c','혼합.txt','1행','구매 처리 절차를 확인합니다.','절차')]
        guide=build_guide(ev,today=date(2026,11,6))
        self.assertEqual([c['title'] for c in guide['cards']],['월간 보고','구매'])
        self.assertEqual(guide['deadlines'][0]['card'],'월간 보고')

    def test_questions_are_prioritized_and_spread_across_work(self):
        from demo import sample_documents
        from engine import extract
        from work_guide import prioritized_questions
        guide=build_guide(extract(sample_documents(date(2026,11,8)))[0],today=date(2026,11,8))
        top,rest=prioritized_questions(guide['questions'])
        self.assertEqual(len(top),5)
        self.assertEqual(len(top)+len(rest),len(guide['questions']))
        self.assertEqual(len({q['card'] for q in top}),5)                       # one per work card
        self.assertTrue(all(sum(q['topic']==t for q in top)<=2 for t in {q['topic'] for q in top}))
        self.assertEqual(top[0]['topic'],'일정')                                 # deadlines first
        self.assertNotIn('업무 묶음 확인 필요',[q['card'] for q in top])
        again,_=prioritized_questions(guide['questions'],answered={top[0]['id']})
        self.assertNotEqual(again[0]['id'],top[0]['id'])                         # answered moves back

    def test_notes_have_separate_provenance_and_revision_history(self):
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'notes.sqlite3'; guide=build_guide(self.corpus()); key=guide['context_key']
            q=guide['questions'][0]
            save_guide_note(key,q['id'],q['question'],'가상 보충 설명','가상전임자',db)
            save_guide_note(key,q['id'],q['question'],'수정한 보충 설명','가상전임자',db)
            notes=list_guide_notes(key,db)
            self.assertEqual(len(notes),1);self.assertEqual(notes[0]['answer'],'수정한 보충 설명')
            self.assertEqual(len(list_guide_notes(key,db,history=True)),2)
            self.assertEqual(list_guide_notes('different-source',db),[])
            text=guide_markdown(guide,notes)
            self.assertIn('전임자 보충 설명 · 문서 원문과 별도',text)
            self.assertIn('자기기입',text)
            with self.assertRaises(ValueError):save_guide_note(key,q['id'],q['question'],'','이름',db)
