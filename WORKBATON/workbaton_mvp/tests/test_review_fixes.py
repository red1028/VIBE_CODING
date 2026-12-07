"""Regression tests for the external (Codex) review findings of 2026-11-07, synthetic data only."""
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
from engine import Evidence, draft
from date_candidates import parse_date_candidates
from export_ui import masked_package
from handover_brief import build_brief, month_items
from handover_export import official_markdown

TODAY = date(2026, 11, 7)


class MaskingEverywhereTests(unittest.TestCase):
    """[높음] 1. masking must cover every downloaded field, not only body text."""

    def test_every_string_field_is_masked(self):
        payload = {'report': '담당 010-1111-2222',
                   'evidences': [{'id': 'E-1', 'filename': '연락처_010-3333-4444.txt', 'location': 'a.kim@korea.kr', 'text': '본문'}],
                   'scope_review': {'scope': '교육', 'items': [{'id': 'E-1', 'reason': '010-5555-6666 포함'}]},
                   'predecessor_notes': [{'question': '010-7777-8888로 연락?', 'author': 'hong@x.go.kr', 'answer': '네'}],
                   'predecessor_note_history': [], 'approved': True}
        out = json.dumps(masked_package(payload, True), ensure_ascii=False)
        for secret in ('2222', '4444', '6666', '8888', 'a.kim@', 'hong@'):
            self.assertNotIn(secret, out)
        self.assertIn('"approved": true', out)          # non-strings untouched

    def test_evidence_json_download_is_masked_in_the_app(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            source = (ROOT / 'app/main.py').read_text(encoding='utf-8')
            self.assertIn("evidence_payload = masked_package(json.loads(evidences_json(included_sources))", source)
            self.assertEqual(len(app.exception), 0)


class ReviewedBodyKeptTests(unittest.TestCase):
    """[높음] 2. predecessor-written quotes and headings must survive export."""

    def test_quotes_and_own_headings_are_kept_and_only_generated_header_dropped(self):
        evidence = [Evidence('E-a', 'a.txt', '1행', '보고서 마감은 2026-11-10까지 제출', '일정')]
        report = ('# AI 업무바통 — 인수인계 초안\n\n> 자동 추출된 **검토 전 초안**입니다. 사실관계와 최신 상태를 전임자가 확인해야 합니다.\n\n'
                  '# 비상 연락 절차\n> 승인 전에는 절대 집행하지 마세요.\n- 마감 확인 [근거: E-a]')
        text = official_markdown(report, evidence, today=TODAY)
        body = text.split('## 2. 인수인계 내용')[1]
        self.assertIn('> 승인 전에는 절대 집행하지 마세요.', body)
        self.assertIn('### 비상 연락 절차', body)
        self.assertNotIn('AI 업무바통 — 인수인계 초안', text)
        self.assertNotIn('자동 추출된', text)


class MonthlyMonthEndTests(unittest.TestCase):
    """[중간] 3. '매월 31일' never produces 2-31 and still appears in every month."""

    def test_month_end_for_every_reference_month(self):
        evidence = [Evidence('E-m', 'b.txt', '1행', '실적은 매월 31일까지 제출', '일정')]
        for reference in (date(2026, 1, 15), date(2026, 2, 10), date(2026, 11, 7)):
            brief = build_brief(evidence, today=reference)
            dues = {m: [x['due'] for x in month_items(brief, m)] for m in range(1, 13)}
            self.assertEqual(dues[2], ['2026-02-28'], reference)
            self.assertEqual(dues[4], ['2026-04-30'], reference)
            self.assertEqual(dues[12], ['2026-12-31'], reference)
            self.assertTrue(all(len(v) == 1 for v in dues.values()), reference)
        self.assertIn('말일', month_items(build_brief(evidence, today=date(2026, 1, 15)), 2)[0]['basis'])


class ShortDateWithTimeTests(unittest.TestCase):
    """[중간] 4. official short dates followed by a time are recognized."""

    def test_time_after_short_date(self):
        def found(text):
            return [c['due_date'] for c in parse_date_candidates(text, reference_date=TODAY)]
        self.assertEqual(found('제출 기한: 11. 11. 18:00까지'), ['2026-11-11'])
        self.assertEqual(found('11.11. 09:30 회의'), ['2026-11-11'])
        self.assertEqual(found('kordoc 4.24.47 버전'), [])
        self.assertEqual(found('1. 2. 3. 목차'), [])


class ReviewedCorrectionTests(unittest.TestCase):
    """[중간] 5. a date corrected in the reviewed draft wins over the source in the summary."""

    def test_corrected_date_is_used_and_marked(self):
        evidence = [Evidence('E-a', 'a.txt', '1행', '보고서 마감은 2026-11-10까지 제출', '일정')]
        report = '- 보고서 마감은 2026-11-20까지 제출 [근거: E-a]'
        brief = build_brief(evidence, today=TODAY, report=report)
        item = month_items(brief, 11)[0]
        self.assertEqual((item['due'], item['corrected_from']), ('2026-11-20', '2026-11-10'))
        row = next(l for l in official_markdown(report, evidence, today=TODAY).splitlines() if 'E-a |' in l and l.startswith('| 2026'))
        self.assertIn('2026. 11. 20.', row)
        self.assertIn('인계자 검토본 정정', row)

    def test_unchanged_draft_keeps_source_dates(self):
        evidence = [Evidence('E-a', 'a.txt', '1행', '보고서 마감은 2026-11-10까지 제출', '일정')]
        brief = build_brief(evidence, today=TODAY, report=draft(evidence))
        self.assertEqual([x['due'] for x in month_items(brief, 11)], ['2026-11-10'])
        self.assertNotIn('corrected_from', month_items(brief, 11)[0])

    def test_ambiguous_correction_is_flagged_not_guessed(self):
        evidence = [Evidence('E-a', 'a.txt', '1행', '보고서 마감은 2026-11-10까지 제출', '일정')]
        report = '- 마감은 2026-11-20 또는 2026-11-25 (협의 중) [근거: E-a]'
        item = month_items(build_brief(evidence, today=TODAY, report=report), 11)[0]
        self.assertEqual(item['due'], '2026-11-10')
        self.assertEqual(item['conflict'], ['2026-11-20', '2026-11-25'])


if __name__ == '__main__':
    unittest.main()


class FinalFilePrivacyTests(unittest.TestCase):
    """ChatGPT review 2: masking must hold in the FINAL HWPX (agency footer, form header/footer)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(self.tmp.name) / 'b.sqlite3'), 'BRIDGE_AUTO_CHECK': '0'})
        env.start(); self.addCleanup(env.stop)

    def test_footer_and_form_header_are_masked_in_the_final_file(self):
        import json as _json
        import org_settings
        from handover_export import (HWPX_OPTIONS, hwpx_options, hwpx_personal_info, hwpx_status,
                                     official_markdown, to_hwpx)
        if not hwpx_status()[0]:
            self.skipTest('kordoc bundle not prepared')
        text = official_markdown('- 내용 [근거: E-y]', [Evidence('E-y', 'b.txt', '1', '본문 010-2222-3333', '기타')],
                                 today=TODAY, mask_pii=True)
        org_settings.save({'footer': '문의 010-1234-5678 / 900101-1234567'})
        masked, _ = to_hwpx(text, hwpx_options(), mask_pii=True)
        self.assertEqual(hwpx_personal_info(masked), [])
        form_options = _json.loads(_json.dumps(HWPX_OPTIONS))
        form_options['page'].update(footer='견본 꼬리말 010-7777-6666', header='머리말 b.lee@korea.kr')
        form, _ = to_hwpx('# 견본\n\n본문', form_options)
        org_settings.save_template(form)
        masked, _ = to_hwpx(text, hwpx_options(), mask_pii=True)
        self.assertEqual(hwpx_personal_info(masked), [])
        from kordoc_reader import read_kordoc
        self.assertTrue(read_kordoc(masked, '.hwpx'))                                   # still a valid document
        unmasked, _ = to_hwpx(text, hwpx_options(), mask_pii=False)
        self.assertTrue(hwpx_personal_info(unmasked))                                   # off really means off


class ForwardedMailAndLessonTests(unittest.TestCase):
    """ChatGPT review 4 and 5."""

    def test_past_experience_is_a_lesson_not_a_current_issue(self):
        from handover_brief import extract_issues
        def state(text):
            issues, lessons = extract_issues([Evidence('a', 'f', 'l', text, 'x')], with_lessons=True)
            return 'current' if issues else 'lesson' if lessons else None
        self.assertEqual(state('작년에 교재 수량 확정이 늦어 인쇄가 지연된 적이 있습니다.'), 'lesson')
        self.assertEqual(state('강사료 지급은 아직 서류 1건이 대기 중입니다.'), 'current')
        self.assertIsNone(state('올해 일정은 지연 없음.'))
        self.assertEqual(state('예전에 미정이던 장소는 확정되었습니다. 현재 강사 섭외는 협의 중입니다.'), 'current')


class MonthlyCorrectionTests(unittest.TestCase):
    """ChatGPT review 3: a monthly day corrected in the reviewed draft is reflected everywhere."""

    def test_monthly_day_correction_matches_in_brief_calendar_and_export(self):
        from handover_brief import annual_calendar
        evidence = [Evidence('E-m', 'b.txt', '1행', '실적은 매월 10일까지 회계과에 보고', '일정')]
        report = '- 실적은 매월 20일까지 회계과에 보고 [근거: E-m]'
        brief = build_brief(evidence, today=TODAY, report=report)
        self.assertEqual(brief['monthly'][0]['day'], 20)
        self.assertIn('2026-02-20', [x['due'] for x in month_items(brief, 2)])
        self.assertIn('20일', annual_calendar(brief)[0]['주요 일정'])
        row = next(l for l in official_markdown(report, evidence, today=TODAY).splitlines() if l.startswith('| 매월'))
        self.assertIn('| 매월 20일 |', row)
        self.assertIn('원문 매월 10일', row)
        ambiguous = build_brief(evidence, today=TODAY, report='- 매월 20일 또는 매월 25일 [근거: E-m]')['monthly'][0]
        self.assertEqual((ambiguous['day'], ambiguous['conflict']), (10, ['매월 20일', '매월 25일']))


class UnsavedEditTests(unittest.TestCase):
    """ChatGPT review 1: unsaved edits survive AI reclassification and its undo."""

    def test_reclassify_requires_consent_and_undo_restores_unsaved_text(self):
        from dataclasses import replace
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'BRIDGE_DB_PATH': str(Path(tmp) / 'u.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            app.text_area(key='editor_view').set_value('내가 고친 중요한 내용 (저장 안 함)').run()
            with patch('local_ai.local_status', return_value=(True, 'ready')):
                app.run()
                button = lambda: next(b for b in app.button if b.label == '내장 AI로 분류하고 초안 정리')
                self.assertTrue(button().disabled)                                   # blocked until consent
                classified = [replace(e, category='현안') for e in app.session_state['evidences']]
                stats = dict(elapsed=1.0, rules=0, cached=0, ai_items=len(classified), requests=1, duplicates=0)
                app.checkbox(key='reclassify_unsaved_ok').check().run()
                with patch('local_ai.classify_evidences', return_value=classified), \
                        patch('local_ai.classification_stats', return_value=stats):
                    button().click().run()
                self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
                self.assertNotEqual(app.text_area(key='editor_view').value, '내가 고친 중요한 내용 (저장 안 함)')
                next(b for b in app.button if b.label == 'AI 분류 이전으로 되돌리기').click().run()
                self.assertEqual(app.text_area(key='editor_view').value, '내가 고친 중요한 내용 (저장 안 함)')
