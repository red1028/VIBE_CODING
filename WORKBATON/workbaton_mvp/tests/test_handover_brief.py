"""Synthetic evidence only. One-page brief: months, people, issues, privacy."""
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import Evidence
from handover_scope import suggest_scope
from handover_brief import build_brief, brief_markdown, extract_contacts, mask, month_items, personal_info_findings


def ev(i, text, name='업무.txt'):
    return Evidence(i, name, f'{i}행', text, '기타')


class BriefTests(unittest.TestCase):
    def test_contest_example_months_people_and_open_issues_with_sources(self):
        corpus = [ev('a', '3월 15일까지 교육 결과를 총무과에 제출. 담당 김민수 주무관, 인사혁신처와 협의 중'),
                  ev('b', '매월 10일까지 회계과에 집행 실적 보고'),
                  ev('c', '월간 보고 마감은 2026-11-13입니다.')]
        brief = build_brief(corpus, today=date(2026, 11, 6))
        self.assertEqual([x['evidence'].id for x in brief['months'][3]], ['a'])
        self.assertEqual([x['evidence'].id for x in brief['monthly']], ['b'])
        self.assertEqual([x['day'] for x in month_items(brief, 3)], [10, 15])
        self.assertEqual([x['due'] for x in month_items(brief, 7)], ['2026-07-10'])
        names = {c['name']: c for c in brief['contacts']}
        self.assertIn('김민수 주무관', names)
        self.assertIn('협의', names['인사혁신처']['roles'])
        self.assertEqual(names['총무과']['mentions'][0]['evidence'].id, 'a')
        self.assertEqual([i['evidence'].id for i in brief['issues']], ['a'])
        text = brief_markdown(brief)
        self.assertIn('### 매월 반복', text)
        self.assertEqual(text.count('집행 실적'), 1)  # monthly item is listed once, not 12 times
        self.assertIn('[근거: a]', text)

    def test_conjunction_and_particles_are_not_people_or_departments(self):
        contacts = extract_contacts([
            ev('a', '참석자 명단 확정과 강의자료 검토가 남았습니다. 결과는 국장 결재 후 송부'),
            ev('b', '효과 분석 결과와 경과를 회의실에서 보고하고 참석 여부와 첨부 서류를 확인'),
            ev('c', '운영지원과 박지영 사무관, 기획재정부에 송부')])
        names = {c['name'] for c in contacts}
        self.assertTrue({'국장', '운영지원과', '박지영 사무관', '기획재정부'} <= names, names)
        for wrong in ('확정과', '결과는 국장', '결과', '경과', '회의실', '여부', '첨부'):
            self.assertNotIn(wrong, names)

    def test_government_units_are_kept_and_generic_words_are_dropped(self):
        units = ('기획재정부 교육부 외교부 행정안전부 국가보훈부 산업통상자원부 인사혁신처 법제처 조달청 '
                 '인사과 환경과 교통과 감사과 재난상황실').split()
        names = {c['name'] for c in extract_contacts([ev('a', ', '.join(units) + '에 협조 요청')])}
        self.assertEqual(set(units) - names, set())
        generic = extract_contacts([ev('b', '전부 확인, 교부 신청, 참석 가능여부, 범정부 과제, 지방정부와 10팀, 참가팀, AI 실험실')])
        self.assertEqual(generic, [])

    def test_titles_followed_by_particles_and_bare_titles(self):
        names = {c['name'] for c in extract_contacts([
            ev('a', '가상인재개발과 김가상 사무관과 협의 중'), ev('b', '박가상 주무관께 제출'),
            ev('c', '국장님 결재 후 송부'), ev('d', '과장급 회의, 사무관과정 교육')])}
        self.assertTrue({'가상인재개발과', '김가상 사무관', '박가상 주무관', '국장'} <= names, names)
        self.assertNotIn('사무관과', names)
        self.assertFalse({'과장급', '사무관과정'} & names)

    def test_official_short_dates_become_monthly_todos(self):
        brief = build_brief([ev('a', '신청서류 메일로 11. 11.까지 제출'), ev('b', '게시 예정(10.26.) · kordoc 4.24.47 일정')],
                            today=date(2026, 11, 6))
        self.assertEqual([x['due'] for x in month_items(brief, 11)], ['2026-11-11'])
        self.assertEqual([x['due'] for x in month_items(brief, 10)], ['2026-10-26'])
        self.assertEqual(sum(len(v) for v in brief['months'].values()), 2)

    def test_scope_exclusions_and_reference_material_stay_out(self):
        corpus = [ev('a', '교육 결과는 3월 15일까지 총무과에 제출, 협의 중'),
                  ev('b', '개인여행 예약은 4월 2일까지 여행사와 협의 중'),
                  ev('c', '교육 과거 사례 참고용 자료: 인사과와 처리 완료된 교육')]
        scope = suggest_scope(corpus, '교육 업무', '교육', '개인여행')
        brief = build_brief(corpus, scope, today=date(2026, 1, 5))
        self.assertEqual(brief['included_count'], 2)
        self.assertFalse(brief['months'][4])
        names = {c['name'] for c in brief['contacts']}
        self.assertIn('총무과', names)
        self.assertNotIn('인사과', names)  # reference material is not a current contact
        self.assertEqual([i['evidence'].id for i in brief['issues']], ['a'])

    def test_personal_information_is_detected_and_masked_without_touching_sources(self):
        source = '담당 010-1234-5678, 주민번호 900101-1234567, 대표 02-2100-1234, a.kim@korea.kr'
        corpus = [ev('a', source + ' 협의 중')]
        self.assertEqual(set(personal_info_findings(corpus)), {'휴대전화번호', '주민등록번호', '전자우편'})
        masked = mask(source)
        for secret in ('5678', '1234567', 'a.kim@'):
            self.assertNotIn(secret, masked)
        brief = build_brief(corpus, today=date(2026, 11, 6))
        self.assertNotIn('5678', brief_markdown(brief))
        self.assertEqual(corpus[0].text, source + ' 협의 중')

    def test_annual_calendar_has_twelve_months_with_monthly_tasks(self):
        from handover_brief import annual_calendar
        brief = build_brief([ev('b', '매월 10일까지 회계과에 보고'), ev('a', '3월 15일까지 교육 결과 제출')], today=date(2026, 11, 6))
        rows = annual_calendar(brief)
        self.assertEqual([r['월'] for r in rows], [f'{m}월' for m in range(1, 13)])
        self.assertEqual(rows[2]['할 일'], 2)                 # March: monthly + dated
        self.assertTrue(all(r['할 일'] >= 1 for r in rows))
        self.assertIn('## 연간 업무 달력', brief_markdown(brief))

    def test_calendar_cards_shade_months_by_dated_deadlines(self):
        from handover_brief import calendar_cards
        brief = build_brief([ev('b', '매월 10일까지 회계과에 보고'), ev('a', '3월 15일까지 교육 결과 제출')], today=date(2026, 11, 6))
        cards = calendar_cards(brief, current_month=11)
        self.assertEqual([c['month'] for c in cards], list(range(1, 13)))
        self.assertEqual((cards[2]['dated'], cards[2]['repeats'], cards[2]['level']), (1, 1, 1))   # March: one deadline + monthly
        self.assertEqual((cards[0]['dated'], cards[0]['level']), (0, 0))                           # January: monthly only
        self.assertEqual(cards[2]['top'][0][0], 15)
        self.assertEqual([c['month'] for c in cards if c['current']], [11])

    def test_empty_and_header_only_material(self):
        brief = build_brief([ev('h', '1열: 담당 | 2열: 기한 | 3열: 비고')], today=date(2026, 11, 6))
        self.assertEqual((brief['contacts'], brief['issues']), ([], []))
        self.assertIn('찾지 못함', brief_markdown(brief))


class BriefScreenTests(unittest.TestCase):
    def test_demo_opens_with_one_page_brief_tab(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            self.assertTrue(app.tabs[0].label.endswith('한 장 요약'), app.tabs[0].label)
            self.assertIn(':material/', app.tabs[0].label)
            headers = [m.value for m in app.markdown]
            for title in ('#### 월별 할 일', '#### 협의할 사람·부서', '#### 진행 중인 현안'):
                self.assertIn(title, headers)
            self.assertTrue(any(m.label == '협의할 사람·부서' and int(m.value) >= 1 for m in app.metric))
            self.assertTrue(any(m.value.startswith('#### 연간 업무 달력') for m in app.markdown))
            app.button(key='cal_3').click().run()
            self.assertEqual(app.session_state['brief_month'], 3)


class ManualTests(unittest.TestCase):
    def test_manual_names_only_controls_that_exist_in_the_app(self):
        import re
        manual = (ROOT / 'app/user_manual.md').read_text(encoding='utf-8')
        sources = ''.join((ROOT / 'app' / name).read_text(encoding='utf-8') for name in
                          ('main.py', 'file_search_ui.py', 'work_guide_ui.py', 'scope_ui.py', 'brief_ui.py', 'demo_ui.py', 'manual_ui.py', 'ui.py', 'export_ui.py', 'org_settings_ui.py',
                           'product.css', 'ai_ui.py', 'model_ui.py', 'model_store.py', 'data_ui.py'))  # CSS uploader text; answer sources; model dialog
        sources += (ROOT / 'assets/ai/manifest.json').read_text(encoding='utf-8')   # model names shown in the dialog
        missing = []
        for label in sorted({m.strip().rstrip(':').strip() for m in re.findall(r'\*\*([^*]+)\*\*', manual)}):
            if any(word in label for word in ('인터넷', '원본', '답변이', 'AI 답변을', '한글 문서', '작업을', '검토 전', '글자가', '어디서', '주의', '알아 둘', '지원 형식', '개인정보', 'AI로 다시', '전임자 인터뷰', '답변 길이', '답변 방식', '월별', '협의할', '진행 중인', '근거 ID', '기준일', '빠른', '전체 AI', '파일 선택', '폴더째', '서버 폴더', '[근거')):
                continue
            if label not in sources:
                missing.append(label)
        self.assertEqual(missing, [], 'manual mentions labels not found in the app')

    def test_manual_button_opens_dialog(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
            app.button(key='open_manual').click().run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            self.assertTrue(any('처음 5분' in m.value for m in app.markdown))


class DemoTourTests(unittest.TestCase):
    def test_demo_has_mixed_formats_and_scope_walkthrough_flags_unrelated_and_old_files(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(tmp) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
            next(b for b in app.button if b.label == '예시자료로 체험하기').click().run()
            names = {e.filename.rsplit('.', 1)[-1] for e in app.session_state['evidences']}
            self.assertTrue({'txt', 'md', 'docx', 'xlsx'} <= names)
            next(b for b in app.button if b.label == '예시 업무 범위로 선별해 보기').click().run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            proposal = app.session_state['scope_proposal']
            by_id = {e.id: e.filename for e in app.session_state['evidences']}
            buckets = {}
            for item in proposal['items']:
                buckets.setdefault(by_id[item['id']], set()).add(item['bucket'])
            self.assertEqual(buckets['체험용_동호회공지.txt'], {'제외 후보'})
            self.assertIn('확인 필요', buckets['체험용_구버전_교육계획.txt'])
            self.assertTrue(any('분류 제안을 만들었습니다' in s.value for s in app.success))
            self.assertEqual(app.text_input(key='review_scope').value, '신입직원 교육 운영')
            self.assertEqual(app.text_input(key='review_exclusions').value, '동호회')
            self.assertFalse(any(k.startswith('guide_notes') for k in app.session_state))  # nothing persisted


if __name__ == '__main__':
    unittest.main()
