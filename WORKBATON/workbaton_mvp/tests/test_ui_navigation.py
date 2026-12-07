"""Exercise navigation with an isolated DB; never read or write user data."""
import os
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import draft, extract


class FakeAnswerStream:
    """Stands in for the engine only; the real screen helper still renders the answer."""
    def __init__(self, text, hits):
        self.request, self.text, self.hits = {'stub': True}, text, hits

    def __iter__(self):
        yield self.text


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(self.tmp.name) / 'ui.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'})
        env.start()
        self.addCleanup(env.stop)
        self.app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
        self.assertHealthy()

    def assertHealthy(self):
        self.assertEqual(len(self.app.exception), 0, [e.message for e in self.app.exception])

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertHealthy()

    def test_welcome_and_import_modes(self):
        self.click('자료 가져오며 시작하기')
        self.assertEqual(self.app.radio(key='workspace_page').value, '자료 가져오기')
        self.assertTrue(next(b for b in self.app.button if b.label == '선택한 자료로 초안 만들기').disabled)
        for mode in ('내 PC 폴더 선택', '인수인계 패키지', '개별 파일·ZIP 업로드'):
            with self.subTest(mode=mode):
                self.app.radio(key='ingest_mode').set_value(mode).run()
                self.assertHealthy()

    def test_server_folder_mode_only_in_server_deployment(self):
        """Desktop users never see the JupyterHub server-folder option; a server deployment does."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('BRIDGE_ALLOWED_ROOTS', None); os.environ.pop('JUPYTERHUB_SERVICE_PREFIX', None)
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
            app.radio(key='workspace_page').set_value('자료 가져오기').run()
            self.assertNotIn('JupyterHub 서버 디렉터리', app.radio(key='ingest_mode').options)
        with patch.dict(os.environ, {'BRIDGE_ALLOWED_ROOTS': self.tmp.name}):
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
            app.radio(key='workspace_page').set_value('자료 가져오기').run()
            app.radio(key='ingest_mode').set_value('JupyterHub 서버 디렉터리').run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])

    def test_menu_says_what_to_do_in_order(self):
        labels = self.app.radio(key='workspace_page').options
        self.assertIn('① 자료 넣기', labels); self.assertIn('② 인수인계서 확인·전달', labels)
        self.assertTrue(any('예시자료로 체험하기' in c.value for c in self.app.caption), [c.value for c in self.app.caption])

    def test_edit_save_navigate_return_and_approve(self):
        evidences, _ = extract([('공개예시.txt', '공개 업무 보고서의 제출 자료를 확인합니다.'.encode())])
        self.app.session_state['evidences'] = evidences
        self.app.session_state['report'] = draft(evidences)
        self.click('자료 가져오며 시작하기')
        self.click('다음: 인수인계서 확인')
        self.app.text_area(key='editor_view').set_value('검토하고 수정한 인수인계서').run()
        self.click('수정 내용 저장')
        self.app.radio(key='workspace_page').set_value('일정·보고서').run()
        self.assertHealthy()
        self.click('지금 분석한 자료를 이 PC에 저장')
        self.click('지금 마감 확인하고 알림 만들기')
        self.app.radio(key='workspace_page').set_value('인수인계서 확인').run()
        self.assertHealthy()
        self.assertEqual(self.app.text_area(key='editor_view').value, '검토하고 수정한 인수인계서')
        labels = {button.label for button in self.app.get('download_button')}
        self.assertTrue({'근거 JSON 다운로드', '전체 인수인계 패키지 JSON 다운로드'} <= labels, labels)
        for choice in ('DOCX', 'Markdown'):
            self.app.radio(key='export_format').set_value(choice).run()
            self.assertIn(f'인수인계서 내려받기 ({choice})', {b.label for b in self.app.get('download_button')})
        self.app.checkbox[0].check().run()
        self.click('확인 완료로 표시')
        self.assertTrue(self.app.session_state['approved'])

    def test_home_resumes_handover_and_edit_shows_unsaved_status(self):
        self.click('예시자료로 체험하기')
        self.app.radio(key='workspace_page').set_value('처음 오셨나요?').run()
        before = self.app.session_state['report']
        self.click('인수인계서 이어서 열기')
        self.assertEqual(self.app.radio(key='workspace_page').value, '인수인계서 확인')
        shown = self.app.text_area(key='editor_view').value
        self.assertNotRegex(shown, r'E-[0-9a-f]{12}')                     # people see '[근거 3]', not codes
        self.assertRegex(shown, r'\[근거 \d+\]')
        self.assertEqual(self.app.session_state['editor'], before)          # stored form unchanged
        self.assertFalse(any('저장하지 않은 수정' in w.value for w in self.app.warning))  # untouched = not 'changed'
        self.app.checkbox[0].check().run()
        self.click('확인 완료로 표시')
        self.app.text_area(key='editor_view').set_value('추가로 수정한 내용').run()
        self.assertTrue(any('저장하지 않은 수정' in w.value for w in self.app.warning))
        self.assertTrue(any('수정 중 · 다시 확인 필요' in m.value for m in self.app.markdown))
        self.click('수정 내용 저장')
        self.assertFalse(any('저장하지 않은 수정' in w.value for w in self.app.warning))
        self.assertEqual(self.app.session_state['report'], '추가로 수정한 내용')
        self.assertFalse(self.app.session_state['approved'])

    def test_import_scope_keeps_unmatched_sources_available_for_review(self):
        self.click('자료 가져오며 시작하기')
        self.app.text_input(key='import_scope').set_value('교육 운영')
        self.app.text_input(key='import_keywords').set_value('교육')
        self.click('이 업무 범위로 자료 선별하기')
        self.app.radio(key='workspace_page').set_value('내 PC 파일 찾기').run()
        self.click('예시 파일로 검색 체험')
        self.app.text_input(key='pc_file_query').set_value('구매 요청')
        self.click('내 PC 파일 검색')
        results = self.app.session_state['pc_search_results']
        purchase = next(r for r in results if '구매절차' in r['name'])
        self.app.multiselect(key='pc_chosen_files').set_value([purchase['id']]).run()
        self.app.checkbox(key='pc_import_classify').uncheck().run()
        self.click('선택한 파일을 인수인계 자료로 가져오기')
        from handover_scope import selected_evidences
        self.assertTrue(self.app.session_state['evidences'])
        self.assertEqual(selected_evidences(self.app.session_state['evidences'], self.app.session_state['scope_review']), [])
        self.assertIn('자료 선별 확인이 필요합니다', self.app.session_state['report'])
        self.assertIn('구매', self.app.session_state['evidences'][0].text)
        self.app.text_input(key='review_scope').set_value('구매 요청 처리')
        self.app.text_input(key='review_keywords').set_value('구매')
        self.click('업무 범위로 분류 제안 만들기')
        next(c for c in self.app.checkbox if c.label.startswith('현재 초안과 편집 내용')).check().run()
        self.click('선별 결과로 초안 다시 만들기')
        self.assertIn('구매 요청', self.app.session_state['report'])

    def test_scope_review_filters_questions_saves_and_restores_full_sources(self):
        from handover_scope import selected_evidences
        from assistant_core import load_handover
        ev, _ = extract([('혼합자료.txt', '교육 자료 제출 마감은 2026-11-13입니다.\n개인여행 예약 마감은 2026-11-14입니다.\n교육 참고용 과거 사례입니다.'.encode())])
        self.app.session_state['evidences'] = ev
        self.app.session_state['report'] = draft(ev)
        self.app.radio(key='workspace_page').set_value('인수인계서 확인').run()
        self.app.text_input(key='review_scope').set_value('교육 운영')
        self.app.text_input(key='review_keywords').set_value('교육')
        self.app.text_input(key='review_exclusions').set_value('개인여행')
        self.click('업무 범위로 분류 제안 만들기')
        self.assertIn('개인여행', self.app.session_state['report'])
        confirm = next(c for c in self.app.checkbox if c.label.startswith('현재 초안과 편집 내용'))
        confirm.check().run()
        self.click('선별 결과로 초안 다시 만들기')
        self.assertNotIn('개인여행', self.app.session_state['report'])
        self.assertIn('## 참고자료', self.app.session_state['report'])
        self.assertEqual(len(self.app.session_state['evidences']), 3)
        chosen = selected_evidences(ev, self.app.session_state['scope_review'])
        self.assertEqual(len(chosen), 2)
        self.app.radio(key='ai_mode').set_value('로컬 근거 검색').run()
        self.app.text_input(key='handover_question').set_value('마감은?')
        with patch('engine.answer', return_value=('선택한 근거만 검색', [])) as search:
            self.click('자료에서 답 찾아보기')
            self.assertEqual(search.call_args.args[1], chosen)
        self.click('수정 내용 저장')
        saved = load_handover()
        self.assertEqual(len(saved['evidences']), 3)
        self.assertEqual(saved['scope_review'], self.app.session_state['scope_review'])
        reopened = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
        self.assertEqual(len(reopened.exception), 0)
        self.assertEqual(reopened.session_state['scope_review'], saved['scope_review'])
        self.assertEqual(reopened.session_state['scope_settings']['scope'], '교육 운영')
        self.click('선별 반영 전 초안으로 되돌리기')
        self.assertIn('개인여행', self.app.session_state['report'])
        self.assertIsNone(self.app.session_state['scope_review'])

    def test_predecessor_interview_saves_revisions_and_restores_with_sources(self):
        from assistant_core import list_guide_notes
        from work_guide import build_guide
        ev, _ = extract([('교육업무.txt', '교육 마감은 2026-11-13입니다.\n교육 처리 절차는 명단 확인 → 안내 발송입니다.'.encode())])
        self.app.session_state['evidences'] = ev
        self.app.session_state['report'] = draft(ev)
        self.app.radio(key='workspace_page').set_value('인수인계서 확인').run()
        self.assertHealthy()
        key = build_guide(ev)['context_key']
        next(t for t in self.app.text_input if t.label == '보충 설명 입력자 · 자기기입').set_value('가상전임자')
        next(t for t in self.app.text_area if t.label == '전임자 보충 설명').set_value('교육지원팀에 최신 양식을 확인합니다.')
        self.click('전임자 보충 설명 저장')
        self.assertEqual(len(list_guide_notes(key)), 1)
        self.assertEqual(list_guide_notes(key)[0]['author'], '가상전임자')
        next(t for t in self.app.text_area if t.label == '전임자 보충 설명').set_value('수정: 교육지원팀의 최신 양식을 사용합니다.')
        self.click('전임자 보충 설명 저장')
        self.assertEqual(len(list_guide_notes(key, history=True)), 2)
        self.click('수정 내용 저장')
        reopened = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
        reopened.radio(key='workspace_page').set_value('인수인계서 확인').run()
        self.assertEqual(len(reopened.exception), 0)
        self.assertTrue(any('수정: 교육지원팀' in t.value for t in reopened.text))
        self.assertTrue(any('전임자 보충 설명' in c.value and '자기기입' in c.value for c in reopened.caption))

    def test_demo_interview_never_writes_notes_to_user_db(self):
        from assistant_core import list_guide_notes
        from work_guide import build_guide
        self.click('예시자료로 체험하기')
        key=build_guide(self.app.session_state['evidences'])['context_key']
        next(t for t in self.app.text_input if t.label == '보충 설명 입력자 · 자기기입').set_value('체험입력자')
        next(t for t in self.app.text_area if t.label == '전임자 보충 설명').set_value('체험 중 입력한 가상 설명입니다.')
        self.click('전임자 보충 설명 저장')
        self.assertEqual(list_guide_notes(key), [])
        self.assertTrue(self.app.session_state['demo_guide_notes'][key])
        self.click('체험 끝내고 내 자료 가져오기')
        self.assertNotIn('demo_guide_notes',self.app.session_state)

    def test_yearless_and_monthly_candidates_filter_by_review_month(self):
        ev, _ = extract([('일정.txt', '교육 제출 마감은 3월 15일까지입니다.\n매월 10일까지 실적표 제출.\n교육 마감은 4월 20일입니다.'.encode())])
        self.app.session_state['evidences']=ev
        self.app.session_state['report']=draft(ev)
        self.app.radio(key='workspace_page').set_value('일정·보고서').run()
        self.app.number_input(key='candidate_reference_year').set_value(2027)
        self.app.selectbox(key='candidate_month').set_value(3).run()
        self.assertHealthy()
        choices=next(s for s in self.app.selectbox if s.label=='검토할 일정 후보')
        self.assertEqual(len(choices.options),2)
        self.assertTrue(all('2027-03-' in option for option in choices.options))
        self.click('선택 후보를 일정 입력란에 반영')
        self.assertEqual(self.app.date_input(key='task_date_input').value, date(2027,3,15))
        self.assertIn('검토 기준연도 2027',self.app.text_area(key='task_detail_input').value)
        from assistant_core import list_tasks
        self.assertEqual(list_tasks(),[])

    def test_ai_classification_disabled_reason_and_ready_state_are_visible(self):
        self.click('자료 가져오며 시작하기')
        with patch('local_ai.local_status',return_value=(False,'로컬 AI 모델이 없습니다.')):
            self.app.run()
            option=next(c for c in self.app.checkbox if c.label=='내장 AI가 내용을 분류해서 초안 만들기')
            self.assertTrue(option.disabled)
            self.assertTrue(any('선택을 잠갔습니다' in warning.value and '모델이 없습니다' in warning.value for warning in self.app.warning))
        with patch('local_ai.local_status',return_value=(True,'시험용 준비 완료')):
            self.app.run()
            option=next(c for c in self.app.checkbox if c.label=='내장 AI가 내용을 분류해서 초안 만들기')
            self.assertFalse(option.disabled)
            option.check().run()
            self.assertTrue(next(c for c in self.app.checkbox if c.label=='내장 AI가 내용을 분류해서 초안 만들기').value)
        self.assertHealthy()

    def test_demo_questions_are_local_and_preserve_stored_data(self):
        from assistant_core import load_knowledge, save_knowledge, list_tasks, list_reports
        from engine import Evidence
        from demo import DEMO_QUESTIONS, sample_documents
        saved = Evidence('saved-example', '보관자료.txt', '1행', '기존 보관자료입니다.', '기타')
        save_knowledge([saved])
        self.click('예시자료로 체험하기')
        self.assertTrue(self.app.session_state['demo_session'])
        self.assertEqual(self.app.radio(key='workspace_page').value, '인수인계서 확인')
        self.assertEqual(len({e.filename for e in self.app.session_state['evidences']}), len(sample_documents()))
        self.assertIn('월간 보고서', self.app.session_state['report'])
        # Even a previously selected company connection must not send demo questions.
        self.app.radio(key='ai_mode').set_value('회사 AI API').run()
        hits = self.app.session_state['evidences'][:1]
        with patch('ai_provider.company_answer') as external_answer, patch('ai_ui.AnswerStream', side_effect=lambda *a, **k: FakeAnswerStream('로컬 AI 생성 답변 [' + hits[0].id + ']', hits)) as local_answer:
            for question in DEMO_QUESTIONS:
                self.click(question)
                self.assertEqual(self.app.text_input(key='handover_question').value, question)
                self.assertTrue(any('로컬 AI 생성 답변' in t.value for t in self.app.text))
            external_answer.assert_not_called()
            self.assertEqual(local_answer.call_count, len(DEMO_QUESTIONS))
        self.click('체험 끝내고 내 자료 가져오기')
        self.assertFalse(self.app.session_state['demo_session'])
        self.assertEqual(self.app.session_state['evidences'], [])
        self.assertEqual(self.app.session_state['report'], '')
        self.assertEqual(self.app.radio(key='workspace_page').value, '자료 가져오기')
        self.assertEqual(load_knowledge(), [saved])
        self.assertEqual(list_tasks(), [])
        self.assertEqual(list_reports(), [])

    def test_demo_cannot_replace_current_work(self):
        self.app.session_state['report'] = '편집 중인 인수인계서'
        self.app.run()
        demo_button = next(b for b in self.app.button if b.label == '예시자료로 체험하기')
        self.assertTrue(demo_button.disabled)
        self.assertEqual(self.app.session_state['report'], '편집 중인 인수인계서')

    def test_saved_handover_reopens_in_new_session(self):
        evidence, _ = extract([('재시작예시.txt', '공개 업무의 마감과 절차를 확인합니다.'.encode())])
        self.app.session_state['evidences'] = evidence
        self.app.session_state['report'] = draft(evidence)
        self.app.radio(key='workspace_page').set_value('인수인계서 확인').run()
        self.app.text_area(key='editor_view').set_value('앱을 재시작해도 유지할 수정본').run()
        self.click('수정 내용 저장')
        self.app.checkbox[0].check().run()
        self.click('확인 완료로 표시')
        reopened = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=30).run()
        self.assertEqual(len(reopened.exception), 0)
        self.assertEqual(reopened.session_state['report'], '앱을 재시작해도 유지할 수정본')
        self.assertEqual(reopened.session_state['evidences'], evidence)
        self.assertTrue(reopened.session_state['approved'])

    def test_failed_ai_classification_preserves_report_and_success_can_be_undone(self):
        from ai_provider import AIError
        from dataclasses import replace
        self.click('예시자료로 체험하기')
        before = self.app.session_state['report']
        # Readiness is intentionally mocked: this verifies UI state handling without native inference.
        with patch('local_ai.local_status', return_value=(True, 'test-ready')):
            self.app.run()
            with patch('local_ai.classify_evidences', side_effect=AIError('분류 실패')):
                self.click('내장 AI로 분류하고 초안 정리')
            self.assertEqual(self.app.session_state['report'], before)
            classified = [replace(e, category='현안') for e in self.app.session_state['evidences']]
            self.assertEqual(self.app.radio(key='review_classification_strategy').value, '빠른 분류')
            self.app.radio(key='review_classification_strategy').set_value('전체 AI 분류').run()
            stats = dict(elapsed=1.0, rules=0, cached=0, ai_items=len(classified), requests=1, duplicates=0)
            with patch('local_ai.classify_evidences', return_value=classified), patch('local_ai.classification_stats', return_value=stats):
                self.click('내장 AI로 분류하고 초안 정리')
            self.assertEqual(self.app.session_state['classification_method'], '내장 AI 분류')
            self.assertNotEqual(self.app.session_state['report'], before)
            self.click('AI 분류 이전으로 되돌리기')
            self.assertEqual(self.app.session_state['report'], before)
            self.assertEqual(self.app.session_state['classification_method'], '규칙 분류')

    def test_pc_file_search_demo_local_question_and_handover_import(self):
        self.app.radio(key='workspace_page').set_value('내 PC 파일 찾기').run()
        self.assertHealthy()
        self.click('예시 파일로 검색 체험')
        self.app.text_input(key='pc_file_query').set_value('구매 요청')
        self.click('내 PC 파일 검색')
        results=self.app.session_state['pc_search_results']
        # The demo mail ('회신 요청') also matches one word; the purchase procedure must rank first.
        self.assertIn('구매절차', results[0]['name'])
        self.app.multiselect(key='pc_chosen_files').set_value([results[0]['id']]).run()
        self.assertHealthy()
        self.app.radio(key='ai_mode').set_value('회사 AI API').run()
        self.app.text_input(key='pc_document_question').set_value('구매 요청 순서는?').run()
        with patch('ai_ui.AnswerStream',side_effect=lambda *a,**k:FakeAnswerStream('로컬 답변 [E-x]',[])) as local_answer, patch('ai_provider.build_opener') as network:
            self.click('선택 문서에 내장 AI로 질문')
            local_answer.assert_called_once()
            network.assert_not_called()
        self.app.checkbox(key='pc_import_classify').uncheck().run()
        self.click('선택한 파일을 인수인계 자료로 가져오기')
        self.assertEqual(self.app.radio(key='workspace_page').value,'인수인계서 확인')
        self.assertIn('구매 요청',self.app.session_state['report'])
        self.assertFalse(self.app.session_state['demo_session'])

    def test_pc_file_import_protects_existing_handover(self):
        self.app.session_state['report']='현재 편집 중인 인수인계서'
        self.app.radio(key='workspace_page').set_value('내 PC 파일 찾기').run()
        self.click('예시 파일로 검색 체험')
        self.app.text_input(key='pc_file_query').set_value('교육 준비')
        self.click('내 PC 파일 검색')
        results=self.app.session_state['pc_search_results']
        self.app.multiselect(key='pc_chosen_files').set_value([results[0]['id']]).run()
        self.assertHealthy()
        button=next(b for b in self.app.button if b.label=='선택한 파일을 인수인계 자료로 가져오기')
        self.assertTrue(button.disabled)
        self.assertEqual(self.app.session_state['report'],'현재 편집 중인 인수인계서')

    def test_folder_picker_fills_path_and_background_prepares_all_txt_md(self):
        from index_jobs import JOBS
        folder=Path(self.tmp.name).resolve()/'선택한업무폴더';folder.mkdir()
        for i in range(32):
            suffix='.md' if i%2 else '.txt'
            (folder/f'이름{i:02}{suffix}').write_text('문서 본문에서만 등장하는 한겨울기획회의 자료입니다.',encoding='utf-8')
        self.app.radio(key='workspace_page').set_value('내 PC 파일 찾기').run()
        with patch('file_search_ui.pick_folder',return_value=str(folder)):
            self.click('폴더 찾아보기…')
        self.assertEqual(self.app.text_input(key='pc_folder_path').value,str(folder))
        self.click('이 폴더 등록하고 본문 검색 준비')
        jobs=JOBS.snapshots()
        self.assertTrue(jobs)
        self.assertEqual(JOBS.wait(jobs[-1]['id'],10),'done')
        self.app.run();self.assertHealthy()
        self.app.text_input(key='pc_file_query').set_value('한겨울기획회의, 없는문구')
        self.click('내 PC 파일 검색')
        self.assertEqual(len(self.app.session_state['pc_search_results']),32)
        self.app.selectbox(key='pc_match_mode').set_value('all')
        self.click('내 PC 파일 검색')
        self.assertEqual(self.app.session_state['pc_search_results'],[])

    def test_completed_background_index_refreshes_last_empty_search(self):
        from file_index import scan_folder
        from index_jobs import JOBS
        folder=Path(self.tmp.name).resolve()/'대기자료';folder.mkdir()
        (folder/'위치메모.md').write_text('파일명에는 없는 본문검색전용어가 있습니다.',encoding='utf-8')
        scan_folder(folder)
        self.app.radio(key='workspace_page').set_value('내 PC 파일 찾기').run()
        self.app.text_input(key='pc_file_query').set_value('본문검색전용어')
        self.click('내 PC 파일 검색')
        self.assertEqual(self.app.session_state['pc_search_results'],[])
        self.click('대기 중인 문서 본문 모두 준비하기')
        for job in JOBS.snapshots():JOBS.wait(job['id'],10)
        self.app.run();self.assertHealthy()
        self.assertEqual(len(self.app.session_state['pc_search_results']),1)
