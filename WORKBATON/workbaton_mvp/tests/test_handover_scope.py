"""Synthetic mixed-duty data; verify conservative filtering and source preservation."""
import copy
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from engine import Evidence
from handover_scope import BUCKETS, suggest_scope, selected_evidences, scoped_draft, valid_review
from assistant_core import load_handover, save_handover


class ScopeTests(unittest.TestCase):
    def corpus(self):
        return [Evidence('a', '혼합자료.txt', '1행', '신입 교육 자료 제출 마감은 2026-11-13입니다.', '일정'),
                Evidence('b', '혼합자료.txt', '2행', '동호회 개인여행 예약은 2026-11-14까지입니다.', '일정'),
                Evidence('c', '배경.txt', '1행', '신입 교육 참고용 과거 사례입니다.', '기타'),
                Evidence('d', '메모.txt', '1행', '아직 확정하지 않은 예산 사항입니다.', '현안')]

    def test_mixed_file_is_split_and_unknown_is_not_discarded(self):
        evidence = self.corpus(); original = copy.deepcopy(evidence)
        state = suggest_scope(evidence, '신입 교육', '교육', '동호회, 개인여행')
        self.assertEqual([i['bucket'] for i in state['items']], list(BUCKETS[i] for i in (0, 2, 1, 3)))
        self.assertEqual([e.id for e in selected_evidences(evidence, state)], ['a', 'c'])
        body = scoped_draft(evidence, state)
        self.assertIn('[근거: a]', body); self.assertIn('## 참고자료', body)
        self.assertIn('[근거: c]', body); self.assertNotIn('개인여행', body)
        self.assertNotIn('예산 사항', body)
        self.assertEqual(evidence, original)
        self.assertEqual(len(state['items']), len(evidence))

    def test_overlapping_exclusions_and_filename_only_require_review(self):
        ev = [Evidence('a', '교육자료.txt', '1행', '이 문장은 다른 작업의 마감입니다.', '일정'),
              Evidence('b', '자료.txt', '2행', '교육 동호회 담당 업무입니다.', '담당')]
        state = suggest_scope(ev, '교육', '교육', '동호회')
        self.assertTrue(all(i['bucket'] == BUCKETS[3] and not i['include'] for i in state['items']))

    def test_duplicate_preserves_representative_and_links_origin(self):
        ev = self.corpus()[:1]
        ev.append(Evidence('duplicate', '복사본.txt', '5행', ev[0].text, '일정'))
        state = suggest_scope(ev, '교육', '교육')
        self.assertEqual([e.id for e in selected_evidences(ev, state)], ['a'])
        self.assertIn('대표 근거 a', state['items'][1]['reason'])
        self.assertIn('혼합자료.txt', state['items'][1]['reason'])
        self.assertEqual(len(ev), 2)

    def test_different_dates_and_completed_actionable_text_require_review(self):
        ev = [Evidence('a', 'v1.txt', '1행', '교육 제출 마감은 2026-11-13입니다.', '일정'),
              Evidence('b', 'v2.txt', '1행', '교육 제출 마감은 2026-11-20입니다.', '일정'),
              Evidence('c', '구버전.txt', '1행', '교육 담당자는 가상담당자입니다.', '담당')]
        state = suggest_scope(ev, '교육', '교육')
        self.assertTrue(all(i['bucket'] == BUCKETS[3] for i in state['items']))
        self.assertTrue(all(not i['include'] for i in state['items']))

    def test_manual_inclusion_changes_draft_without_source_mutation(self):
        ev = self.corpus(); state = suggest_scope(ev, '교육', '교육', '개인여행')
        state['items'][3].update(bucket=BUCKETS[0], include=True)
        self.assertIn('예산 사항', scoped_draft(ev, state))
        self.assertNotIn('개인여행', scoped_draft(ev, state))
        self.assertEqual(len(ev), 4)

    def test_invalid_or_changed_sources_do_not_silently_filter(self):
        ev = self.corpus(); state = suggest_scope(ev, '교육', '교육')
        state['items'][0]['include'] = 'false'
        self.assertFalse(valid_review(ev, state))
        self.assertEqual(selected_evidences(ev, state), ev)
        state = suggest_scope(ev, '교육', '교육')
        self.assertFalse(valid_review(ev[:-1], state))
        with self.assertRaises(ValueError): suggest_scope(ev, '', '')
        with self.assertRaises(ValueError): scoped_draft(ev, {**state, 'items': [dict(i, include=False) for i in state['items']]})

    def test_save_restores_all_sources_and_scope_and_clears_stale_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / 'data.sqlite3'; ev = self.corpus()
            state = suggest_scope(ev, '교육', '교육', '개인여행')
            save_handover(scoped_draft(ev, state), ev, approved=True, db=db, scope_review=state)
            saved = load_handover(db)
            self.assertEqual(saved['scope_review'], state)
            self.assertEqual(saved['evidences'], ev)
            self.assertTrue(saved['approved'])
            self.assertEqual([e.id for e in selected_evidences(ev, saved['scope_review'])], ['a', 'c'])
            with self.assertRaises(ValueError): save_handover('bad', ev[:-1], db=db, scope_review=state)
            self.assertEqual(load_handover(db)['scope_review'], state)
            save_handover('새 인수인계서', ev, db=db)
            self.assertIsNone(load_handover(db)['scope_review'])

    def test_legacy_db_migrates_without_losing_approved_body(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / 'legacy.sqlite3'
            con = sqlite3.connect(db)
            try:  # sqlite3's context manager commits but does not close; Windows then cannot delete the file.
                with con:
                    con.execute('CREATE TABLE handover(id INTEGER PRIMARY KEY, body TEXT, evidence_json TEXT, approved INTEGER, saved_at TEXT)')
                    con.execute("INSERT INTO handover VALUES(1, '기존 검토문', '[]', 1, '2026-11-06')")
            finally:
                con.close()
            saved = load_handover(db)
            self.assertEqual(saved['report'], '기존 검토문')
            self.assertTrue(saved['approved']); self.assertIsNone(saved['scope_review'])
