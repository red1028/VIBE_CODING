import json, os, sqlite3
from datetime import datetime, date
from pathlib import Path
import streamlit as st
from engine import Evidence, SUPPORTED, extract, draft, answer, evidences_json
from demo import DEMO_QUESTIONS, sample_documents
from handover_scope import suggest_scope, selected_evidences, scoped_draft
from scope_ui import scope_form, render_scope_review
from local_ai import LocalAI, local_status, local_answer, classify_evidences, classification_stats, generate, inference_stats, release_model
from ai_provider import AIError, CompanyAI, check_connection, company_answer
from ui import apply_theme, apply_deferred_state, defer_state, tab_labels, sidebar_brand, workspace_masthead, workspace_header, section_heading, welcome, footer
from assistant_core import (
    save_knowledge, load_knowledge, save_handover, load_handover, add_task, list_tasks, set_task_status,
    run_due, list_inbox, list_reports, update_report, approve_report,
    extract_candidate_tasks, export_report_docx,
)


def clear_company_key():
    st.session_state['company_api_key'] = ''


def show_answer(query, evidences, numbered=None, compact=False):
    """numbered: the list whose order gives '근거 N' (the open handover), so answers match the editor.
    compact: the sources go in one collapsed box (the narrow AI 도우미 panel)."""
    from date_candidates import month_request
    numbered = numbered or evidences
    numbers = source_refs.numbering(numbered)
    requested_month = month_request(query)
    if requested_month:
        st.caption(f'일정 검색 기준: {requested_month[0]}년 {requested_month[1]}월 · 연도 없는 날짜·매월 일정은 이 기준으로 검색합니다. 원문과 적용 연도를 확인하세요.')
    selected_mode = ai_mode
    if st.session_state.get('demo_session', False) and selected_mode == '회사 AI API':
        selected_mode = '내장 로컬 AI'
    try:
        if selected_mode == '내장 로컬 AI':
            from ai_ui import stream_local_answer
            result, hits = stream_local_answer(query, evidences, local_config, detail=st.session_state.get('local_answer_detail','brief'), numbered=numbered)
            st.caption('이 PC의 AI가 만든 답변(경량 sLLM) · 인터넷으로 보내지 않음 · 날짜와 사실은 아래 출처로 확인하세요.')
            stats=inference_stats()
            if stats:
                st.caption(f'답변 준비 {stats["total_seconds"]:.1f}초 · ' + ('준비된 AI 재사용' if stats['reused_model'] else '첫 모델 준비 시간 포함'))
        elif selected_mode == '회사 AI API':
            with st.spinner('회사 AI가 검색된 근거를 바탕으로 답변을 작성하고 있습니다...'):
                result, hits = company_answer(query, evidences, company_config)
            st.text(source_refs.readable_ids(result, numbered))
            st.caption('회사 AI 생성 답변 · 근거와 날짜는 담당자가 확인하세요.')
        else:
            result, hits = answer(query, evidences)
            st.markdown(source_refs.readable_ids(result, numbered))
            st.caption('문서 원문 검색 결과 · AI가 생성한 답변이 아닙니다.')
    except AIError as exc:
        st.error(str(exc))
        result, hits = answer(query, evidences)
        st.warning('AI 답변을 만들지 못했습니다. 아래에는 원문 검색 결과를 표시합니다.')
        st.markdown(source_refs.readable_ids(result, numbered))
    from ai_ui import render_hits
    if compact and hits:
        with st.expander(f'답변에 쓴 근거 {len(hits)}건 · 원문 보기'):
            render_hits(hits, numbered, title='근거')
    else:
        render_hits(hits, numbered)
    return result, hits

st.set_page_config(page_title='해빈살려 | 공공업무 인수인계',page_icon=':material/swap_horiz:',layout='wide')
apply_theme()

if 'evidences' not in st.session_state:
    saved_handover = load_handover()
    if saved_handover:
        st.session_state.update(saved_handover)
        saved_scope = saved_handover.get('scope_review')
        if saved_scope:
            st.session_state['scope_settings'] = {key: saved_scope.get(key, '') for key in ('scope', 'keywords', 'exclusions')}

apply_deferred_state()          # before any widget: changes requested by tools drawn below the editor
import auto_check
auto_check.start_background()   # deadline check while the app runs (interval chosen on screen)

for key,default in [('evidences',[]),('report',''),('approved',False),('logs',[])]:
    if key not in st.session_state:st.session_state[key]=default

# The editor widget ('editor_view') shows '[근거 3]'; 'editor' keeps the stored form '[근거: E-…]' that
# saving, review corrections and the unsaved-change checks use. Typing updates 'editor' here, before
# any of those checks run; a new draft or an undo (which replace or drop 'editor') redraws the view.
import source_refs
if 'editor_view' in st.session_state and st.session_state.get('editor_view_source') == st.session_state.get('editor', st.session_state.report):
    st.session_state['editor'] = source_refs.to_storage(st.session_state['editor_view'], st.session_state.evidences)
    st.session_state['editor_view_source'] = st.session_state['editor']

def go_to(page):
    st.session_state['workspace_page'] = page


PAGES = ['처음 오셨나요?', '자료 가져오기', '인수인계서 확인', '일정·보고서', '내 PC 파일 찾기']


def show_protected(logs):
    """Name password/DRM-protected files outside the collapsed log: the user must act on them."""
    names = [m.split(' (보호된 문서:')[0].removeprefix('오류: ') for m in logs if '(보호된 문서:' in m]
    if names:
        st.warning(f'암호·문서보안(DRM)으로 보호된 것으로 보이는 파일 {len(names)}개는 읽지 못했습니다: '
                   + ', '.join(names[:8]) + (' 외' if len(names) > 8 else '')
                   + ' — 기관 문서보안 프로그램에서 해제한 사본이나 PDF 사본을 넣어 주세요.')


def evidences_for(evidence_ids):
    """Stored evidence for just the files chosen this time, in their original order."""
    wanted = {ident: n for n, ident in enumerate(evidence_ids)}
    return sorted((e for e in load_knowledge() if e.id in wanted), key=lambda e: wanted[e.id])


def clear_scope_review():
    for key in ('scope_review', 'scope_proposal', 'before_scope_review'):
        st.session_state.pop(key, None)


def start_demo():
    # Keep an in-progress handover intact, including when this callback is called again.
    if st.session_state.evidences or st.session_state.report:
        return
    clear_scope_review()
    st.session_state.pop('demo_guide_notes', None)
    evidences, logs = extract(sample_documents())
    st.session_state.update(evidences=evidences, report=draft(evidences),
                            approved=False, logs=logs, demo_session=True, classification_method='규칙 분류')
    st.session_state.pop('editor', None)
    st.session_state.pop('handover_question', None)
    st.session_state.pop('before_ai_classification', None)
    go_to(PAGES[2])


def finish_demo():
    if st.session_state.get('demo_session', False):
        clear_scope_review()
        st.session_state.pop('demo_guide_notes', None)
        st.session_state.update(evidences=[], report='', approved=False, logs=[], demo_session=False)
        st.session_state.pop('editor', None)
        st.session_state.pop('handover_question', None)
    st.session_state.pop('before_ai_classification', None)
    go_to(PAGES[1])

if '_next_workspace_page' in st.session_state:
    st.session_state['workspace_page'] = st.session_state.pop('_next_workspace_page')

with st.sidebar:
    sidebar_brand()
    # Labels say what to do, in order (① → ②); the extra tools come after the main flow.
    navigation_labels = {'처음 오셨나요?': '처음 화면', '자료 가져오기': '① 자료 넣기', '인수인계서 확인': '② 인수인계서 확인·전달',
                         '일정·보고서': '일정·보고서', '내 PC 파일 찾기': '내 PC 파일 찾기'}
    MENU_HELP = {'처음 오셨나요?': '처음이면 화면 위쪽의 ‘예시자료로 체험하기’부터 눌러 보세요.',
                 '자료 가져오기': '전임자의 파일이나 폴더를 넣으면 인수인계서 초안을 자동으로 만듭니다.',
                 '인수인계서 확인': '초안을 고치고 확인한 뒤, 한글(HWPX) 파일로 내려받아 전달합니다. 후임자는 여기서 질문합니다.',
                 '일정·보고서': '도구 · 자료에서 찾은 마감 일정을 등록하고 알림·보고서 초안을 만듭니다.',
                 '내 PC 파일 찾기': '도구 · 자료를 어디 뒀는지 모를 때 파일 이름과 내용으로 찾습니다.'}
    page = st.radio('업무 메뉴', PAGES, key='workspace_page', format_func=lambda value: navigation_labels[value], label_visibility='collapsed')
    st.caption(MENU_HELP[page])
    from manual_ui import manual_button
    manual_button()
    from org_settings_ui import settings_button
    settings_button()
    from data_ui import data_button
    data_button()
    with st.expander('지원 파일·기술 정보'):
        from kordoc_reader import configuration as hangul_configuration, configuration_warning as hangul_warning, VERSION as KORDOC_VERSION
        try:
            if hangul_warning():
                st.warning(hangul_warning() + ' · 자동 모드에서는 기본 파서로 읽습니다.')
            st.caption(f'HWPX: kordoc {KORDOC_VERSION} · 표 구조 추출 / HWP: 기본 문단 추출 · 삽입 이미지 OCR 제외' if hangul_configuration() else '한글 읽기: 기본 문단 추출 · 표 구조 복원 제한')
        except ValueError as exc:
            st.warning(str(exc))
        st.caption('지원 형식: TXT, MD, PDF(스캔 OCR 포함), DOCX, XLSX, PPTX(텍스트), HWP, HWPX, 메일 EML(첨부파일 포함)')
        st.caption('PDF 이미지 영역은 한국어·영어를 로컬 OCR로 읽습니다. 날짜·수치를 원문과 대조하세요. HWP는 암호·DRM 없는 5.x 본문을 지원합니다.')
        st.caption('PDF 최대 500쪽, OCR 최대 50쪽/파일입니다. HWP 표 셀의 텍스트는 문단 단위로 읽으며 원본 서식·쪽번호·수식·이미지 글자는 복원하지 않습니다.')
        st.caption('본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.')
    local_config = LocalAI.bundled()
    local_ready, local_detail = local_status(local_config)
    st.caption('AI는 이 PC 안에서만 작동합니다' if local_ready else 'AI 모델이 아직 없습니다 · 문서 읽기·초안·검색은 됩니다')
    from model_ui import model_button
    model_button(local_ready)
    with st.expander('AI 상태·설정'):
        ai_mode = st.radio('답변 생성 방식', ['내장 로컬 AI', '로컬 근거 검색', '회사 AI API'], format_func=lambda value: {'내장 로컬 AI': '내장 AI · 인터넷 없이 답변', '로컬 근거 검색': '문서 검색만 · AI 생성 없음', '회사 AI API': '회사 AI로 답변받기'}[value], key='ai_mode')
        company_config = None
        if ai_mode == '회사 AI API':
            company_url = st.text_input('회사 AI API 주소', placeholder='https://ai.example.org/v1', key='company_api_url')
            company_model = st.text_input('모델명', placeholder='회사에서 안내한 모델 ID', key='company_ai_model')
            company_key = st.text_input('API 키', type='password', key='company_api_key')
            company_config = CompanyAI(company_url, company_model, company_key)
            st.caption('OpenAI 호환 Chat Completions API를 지원합니다. 키는 현재 세션에서만 사용하며 파일·DB·내보내기에 저장하지 않습니다.')
            st.caption('답변 버튼을 누르면 질문과 검색된 근거 최대 5건의 발췌·파일명·위치를 입력한 회사 API로 전송합니다. HTTPS 주소를 권장하며 HTTP는 키와 내용이 암호화되지 않습니다.')
            if st.button('회사 AI 연결 확인'):
                try:
                    with st.spinner('문서 없이 연결을 확인하고 있습니다...'):
                        check_connection(company_config)
                    st.success('회사 AI 응답 확인 완료')
                except AIError as exc:
                    st.error(str(exc))
            st.button('API 키 지우기', on_click=clear_company_key)
        elif ai_mode == '내장 로컬 AI':
            st.caption(local_detail)
            st.caption('AI를 한 번 준비하면 다음 질문에서 계속 재사용합니다. 인터넷과 API 키가 필요하지 않습니다. 15분 동안 사용하지 않으면 메모리를 반환합니다.')
            st.radio('답변 길이',['brief','detailed'],format_func=lambda v:{'brief':'간결한 답변 · 빠르게','detailed':'자세한 답변'}[v],key='local_answer_detail')
            if st.session_state.pop('local_ai_released',False):st.info('AI 메모리를 반환했습니다. 다음 질문에서 다시 준비합니다.')
            if st.button('AI 메모리 비우기'):
                release_model()
                st.session_state['local_ai_released']=True
                st.session_state['ai_preload_started']=True  # do not reload what the user just released
                st.rerun()
            if st.button('내장 AI 실행 확인', disabled=not local_ready):
                try:
                    with st.spinner('내장 모델을 실제 실행하고 있습니다...'):
                        result = generate('한국어로 짧게 답하세요.', {'request': '준비 완료라고만 답하세요.'}, local_config, max_tokens=24)
                    st.success('내장 AI 응답 확인 완료')
                    st.text(result)
                except AIError as exc:
                    st.error(str(exc))
        else:
            st.caption('문서의 단어를 비교해 원문을 찾습니다. AI 문장 생성은 사용하지 않습니다.')
    # Load the model in the background once the user opens the import page (AI classification)
    # or the handover (questions), so the first AI step does not also pay the ~6s load time. Once per session; never after
    # the user released memory. BRIDGE_AI_PRELOAD=0 disables it (tests, low-RAM PCs).
    if (local_ready and ai_mode == '내장 로컬 AI' and (page == PAGES[2] and st.session_state.evidences or page == PAGES[1])
            and os.getenv('BRIDGE_AI_PRELOAD', '1') != '0'
            and not st.session_state.get('ai_preload_started')):
        st.session_state['ai_preload_started'] = True
        import threading
        from local_ai import prepare_model
        def _preload(config=local_config):
            try:
                prepare_model(config)
            except AIError:
                pass  # the first real question reports the error to the user
        threading.Thread(target=_preload, daemon=True, name='workbaton-ai-preload').start()

# Directory ingest: registered path, uploaded files, and incremental synchronization.
from source_manager import preview, sync, source_status, allowed_roots
from local_folder import sync_local_upload, local_upload_status, validate_uploaded_files, MAX_FILE_BYTES

def classification_options(key):
    return st.radio('분류 방식', ['빠른 분류', '전체 AI 분류'], key=key,
                    help='빠른 분류는 명확한 단일 주제는 규칙으로, 나머지는 AI로 분류합니다. 전체 AI 분류는 모든 고유 내용을 AI로 확인합니다. 같은 모델로 완료한 내용은 재사용합니다.', horizontal=True)


def run_classification(evidences, key):
    mode = st.session_state.get(key, '빠른 분류')
    progress = st.progress(0, text='분류할 내용과 이전 결과를 확인하고 있습니다...')
    def update(done, total):
        stats = classification_stats()
        progress.progress(done / total if total else 1.0,
            text=f"{done}/{total}건 완료 · 규칙 {stats.get('rules', 0)} · 이전 결과 {stats.get('cached', 0)} · AI 요청 {stats.get('requests', 0)}회")
    result = classify_evidences(evidences, local_config, on_progress=update,
                               strategy='hybrid' if mode == '빠른 분류' else 'full', use_cache=True)
    stats = classification_stats()
    st.caption(f"{mode} · {stats['elapsed']:.1f}초 · 규칙 {stats['rules']}건 · 이전 결과 {stats['cached']}건 · AI 고유 내용 {stats['ai_items']}건 / {stats['requests']}회 요청 · 중복 {stats['duplicates']}건")
    return result, '규칙 + 내장 AI 분류' if mode == '빠른 분류' else '내장 AI 분류'


def prepare_report(evidences, use_ai=False):
    evidences = list(evidences)
    st.session_state['classification_method'] = '규칙 분류'
    if use_ai and evidences:
        try:
            evidences, method = run_classification(evidences, 'ingest_classification_strategy')
            st.session_state['classification_method'] = method
        except AIError as exc:
            st.error(str(exc))
            st.warning('내장 AI 분류에 실패해 원문을 규칙으로 정리한 초안을 표시합니다. AI 분류 완료 상태가 아닙니다.')
    clear_scope_review()
    settings = st.session_state.get('scope_settings')
    if settings:
        state = suggest_scope(evidences, **settings)
        st.session_state['scope_review'] = state
        if not selected_evidences(evidences, state):
            return evidences, '# 자료 선별 확인이 필요합니다' + '\n\n업무 범위에 기본 포함할 근거를 찾지 못했습니다. 업무 범위·자료 선별에서 확인 필요 자료의 원문을 확인하고 포함 여부를 선택해 주세요.'
        return evidences, scoped_draft(evidences, state)
    return evidences, draft(evidences)


workspace_masthead()
dashboard_slot = st.container()
st.markdown('<div class="wb-workspace-notice"><span class="wb-notice-label">이용 안내</span> 공개·가상 자료로 먼저 확인하세요. 등록한 원본 파일은 수정하지 않습니다.<span class="wb-preview-label">출품 버전</span></div>', unsafe_allow_html=True)

if st.session_state.get('demo_session', False):
    from demo_ui import render_demo_tour
    render_demo_tour(finish_demo)

if page == PAGES[0]:
    if st.session_state.report or st.session_state.evidences:
        with st.container(border=True, key='resume_handover'):
            resume_copy, resume_action = st.columns([3, 1], vertical_alignment='center')
            with resume_copy:
                st.caption('이어서 작업하기' if not st.session_state.get('demo_session', False) else '예시자료 체험 중')
                st.subheader('검토한 인수인계서를 전달하세요' if st.session_state.approved else '작성 중인 인수인계서가 있어요')
                document_count = len({e.filename for e in st.session_state.evidences})
                st.write(f'문서 {document_count:,}개 · 근거 {len(st.session_state.evidences):,}건')
                st.caption('출처 확인·파일 받기 탭에서 전달용 파일을 내려받으세요.' if st.session_state.approved else '초안을 열어 원문과 대조하고, 수정 내용을 저장하세요.')
            with resume_action:
                st.button('인수인계서 이어서 열기', on_click=go_to, args=(PAGES[2],),
                          type='primary', use_container_width=True)
        st.markdown('### 다른 작업 바로가기')
    else:
        # First-time visitors must see how to start without scrolling past the hero banner.
        with st.container(border=True, key='first_visit'):
            intro, try_demo, own_files = st.columns([3, 1.2, 1.2], vertical_alignment='center')
            with intro:
                st.markdown('**처음이신가요?** 예시자료로 1분 만에 둘러보거나, 바로 내 업무 파일을 넣어 시작하세요.')
            with try_demo:
                st.button('예시자료로 체험하기', on_click=start_demo, type='primary', width='stretch', key='demo_start_top')
            with own_files:
                st.button('내 파일 넣기', on_click=go_to, args=(PAGES[1],), width='stretch', key='import_start_top')
        welcome()
    for card_number, (column, (target, title, description, button)) in enumerate(zip(st.columns(3, gap='medium'), (
        (PAGES[1], '① 자료 넣기', 'PDF, 한글, 엑셀 등 업무 문서를 선택하세요. 문서를 읽고 인수인계서 초안을 준비합니다.', '자료 가져오며 시작하기'),
        (PAGES[2], '② 인수인계서 확인·전달', '준비된 초안을 고치고, 궁금한 내용을 질문하고, 파일로 내려받으세요.', '인수인계서 확인하기'),
        (PAGES[3], '도구 · 일정과 보고서', '업무자료를 보관하고 마감 일정, 알림, 보고서 초안을 관리하세요.', '일정·보고서 열기'),
    ))):
        with column, st.container(border=True, key=f'home_card_{card_number}'):
            st.subheader(title)
            st.write(description)
            st.button(button, on_click=go_to, args=(target,), use_container_width=True,
                      type='primary' if target == PAGES[1] and not st.session_state.report else 'secondary')
    with st.container(border=True):
        demo_copy, demo_action = st.columns([3, 1], vertical_alignment='center')
        with demo_copy:
            st.markdown('**처음 사용하시나요? 예시자료로 먼저 살펴보세요.**')
            st.caption('가상의 월간 보고·구매·교육 자료로 인수인계서와 근거 질의를 체험합니다. 이 PC에 자료를 저장하지 않습니다.')
        with demo_action:
            st.button('예시자료로 체험하기', on_click=start_demo, width='stretch',
                      disabled=bool(st.session_state.evidences or st.session_state.report))
            from demo import demo_zip
            st.download_button('예시자료 ZIP 내려받기', demo_zip(), '해빈살려_모의데이터.zip', mime='application/zip',
                               width='stretch', key='demo_zip_download',
                               help='가상 업무자료 9개(메일 포함)와 안내문입니다. ‘① 자료 넣기’에서 그대로 올려 폴더째 가져오기를 연습할 수 있습니다.')
        if st.session_state.evidences or st.session_state.report:
            st.caption('진행 중인 작업이 있습니다. ② 인수인계서 확인·전달에서 이어서 작업하세요.')
    with st.expander('자료를 어디에 뒀는지 기억나지 않나요?'):
        st.write('내 PC 파일 찾기에서 폴더를 등록해 파일명과 본문을 검색하고, 찾은 파일로 인수인계서를 시작할 수 있어요.')
        st.button('내 PC 파일 찾기로 이동', on_click=go_to, args=(PAGES[4],), use_container_width=True)
    with st.expander('자주 묻는 질문'):
        st.markdown('**AI를 연결해야 하나요?**  \n내장 AI가 이 PC에서 문서 분류와 답변을 처리합니다. 인터넷이나 API 키가 필요하지 않습니다. 회사 AI는 선택 설정입니다.')
        st.markdown('**가져온 자료는 어디에 보관되나요?**  \n폴더로 등록한 자료의 검색용 텍스트는 이 PC에 보관됩니다. 개별 파일 분석 결과는 일정·보고서 → 보관한 자료에서 직접 저장해 주세요.')
        st.markdown('**앱을 닫아도 인수인계서가 남나요?**  \n내용 확인·수정에서 수정 내용 저장 또는 확인 완료를 누르면 이 PC에 보관됩니다. 예시자료 체험은 세션에만 유지됩니다. 전달용 파일도 내려받을 수 있어요.')

if page == PAGES[1]:
    section_heading('01', '업무자료를 가져와 주세요', '문서 한 개로 시작해도 좋아요. 자료를 읽고 인수인계서 초안을 준비해 드립니다.')
    with st.expander('인수받을 업무부터 지정하기 · 선택'):
        scope_form('import')
    with st.expander('AI 분류 설정 · 기본값 그대로 두셔도 됩니다'):
        use_ai_classification = st.checkbox('내장 AI가 내용을 분류해서 초안 만들기', value=local_ready and ai_mode == '내장 로컬 AI', disabled=not local_ready, help='이 PC의 CPU로 처리합니다. 자료가 많으면 시간이 걸립니다. 해제하면 규칙 분류로 빠르게 초안을 만듭니다.')
        if use_ai_classification:
            classification_options('ingest_classification_strategy')
    if not local_ready:
        st.warning('내장 AI 분류를 사용할 수 없어 선택을 잠갔습니다. ' + local_detail)
        st.caption('모델·엔진이 준비되면 이 화면을 다시 열어 선택할 수 있습니다. 기본 문서 추출로 초안을 만드는 기능은 사용할 수 있습니다.')
    # The server-folder mode belongs to the separate JupyterHub deployment; desktop users never need it.
    server_deployment = bool(os.getenv('JUPYTERHUB_SERVICE_PREFIX') or os.getenv('BRIDGE_ALLOWED_ROOTS'))
    ingest_modes = ['개별 파일·ZIP 업로드', '내 PC 폴더 선택', '인수인계 패키지'] + (['JupyterHub 서버 디렉터리'] if server_deployment else [])
    mode=st.radio('어떤 자료를 가져올까요?', ingest_modes, format_func=lambda value: {'개별 파일·ZIP 업로드': '파일 선택 · 간편 시작', '내 PC 폴더 선택': '폴더째 가져오기', '인수인계 패키지': '받은 인수인계 이어받기', 'JupyterHub 서버 디렉터리': '서버 폴더 · 관리자용'}[value], horizontal=True, key='ingest_mode')
    if mode=='인수인계 패키지':
        st.markdown('#### 전임자에게 받은 인수인계 이어받기')
        st.caption('전임자가 ‘출처 확인·파일 받기 → 전체 인수인계 패키지 JSON 다운로드’로 보낸 파일을 넣으면, 이 PC에서 인수인계서·원문 근거·업무 선별·전임자 보충 설명을 그대로 이어서 봅니다.')
        st.caption('원본 파일은 패키지에 들어 있지 않아 이 PC에서 원본을 다시 읽거나(OCR 포함) 내 PC 파일 검색에 넣을 수는 없습니다. 개인정보를 가린 패키지는 가린 상태로 옵니다.')
        package_file=st.file_uploader('인수인계 패키지(JSON) 고르기',type=['json'],key='package_upload')
        replace_ok=True
        if st.session_state.evidences or st.session_state.report:
            replace_ok=st.checkbox('지금 열려 있는 인수인계서 대신 받은 패키지로 바꾸겠습니다. 필요한 수정본은 저장했습니다.',key='package_replace_ok')
        if st.button('패키지 불러와 이어서 작업하기',type='primary',disabled=package_file is None or not replace_ok):
            from handover_package import load_package, continue_on_this_pc
            try:
                package=load_package(package_file.getvalue())
                updates=continue_on_this_pc(package)
            except (ValueError, OSError, sqlite3.Error) as exc:
                st.error(str(exc))
            except Exception as exc:                  # never lose the open handover to an unexpected package
                st.error(f'패키지를 불러오지 못했습니다. 지금 열려 있는 인수인계서는 그대로입니다. ({type(exc).__name__})')
            else:
                clear_scope_review()
                for key in ('editor','before_ai_classification','before_scope_review','demo_guide_notes'):st.session_state.pop(key,None)
                st.session_state.update(updates)
                notice=f'인수인계 패키지를 불러왔습니다 · 근거 {len(package["evidences"])}건 · 전임자 보충 설명 {len(package["notes"])}건'
                if package['scope_warning']:notice+=' · '+package['scope_warning']
                if package['masked']:notice+=' · 개인정보를 가린 패키지입니다'
                st.session_state['_deferred_message']=notice
                st.session_state['_next_workspace_page']=PAGES[2]
                st.rerun()
    if mode=='JupyterHub 서버 디렉터리':
        st.caption('지정 경로 및 하위 폴더를 읽기 전용으로 검색합니다. 허용 경로 밖 또는 심볼릭 링크는 차단합니다.')
        st.code('\n'.join(str(r) for r in allowed_roots()), language='text')
        root_path=st.text_input('JupyterHub 서버에서 읽을 수 있는 전임자 자료 디렉터리',
            value=str(Path.home()/'work'/'전임자_업무자료'))
        a,b=st.columns(2)
        if a.button('폴더 문서 미리보기'):
            try:
                result=preview(root_path)
                st.session_state['source_preview']=result
            except Exception as exc:st.error(f'미리보기 실패: {exc}')
        if b.button('신규·변경 파일 동기화',type='primary'):
            try:
                with st.spinner('문서를 분석하여 장기 업무지식에 등록하고 있습니다...'):
                    summary=sync(root_path)
                st.session_state['source_sync_summary']=summary
                prepared, report = prepare_report(evidences_for(summary['evidence_ids']), use_ai_classification)
                if use_ai_classification:
                    save_knowledge(prepared)
                st.session_state.evidences=prepared
                st.session_state.report=report
                st.session_state.approved=False
                st.session_state.pop('editor', None)
                st.session_state['demo_session'] = False
                st.session_state.pop('before_ai_classification', None)
                st.success(f'변경 {summary["changed"]}개 · 유지 {summary["unchanged"]}개 · 삭제 반영 {summary["removed"]}개 · 추가 근거 {summary["new_evidences"]}개')
            except Exception as exc:st.error(f'동기화 실패: {exc}')
        if 'source_preview' in st.session_state:
            info=st.session_state.source_preview
            st.write(f'발견 {len(info["files"])}개 문서 (이전 등록 {info["previous"]}개)')
            if info['files']:st.dataframe(info['files'],hide_index=True)
            for msg in info['skipped'][:10]:st.warning(msg)
        if 'source_sync_summary' in st.session_state:
            info=st.session_state.source_sync_summary
            for msg in (info['skipped']+info['errors']+info.get('warnings', []))[:20]:st.warning(msg)
        st.markdown('**등록된 자료 위치**')
        existing=source_status()
        if existing:st.dataframe(existing,hide_index=True)
        else:st.caption('아직 등록된 디렉터리가 없습니다.')
        st.info('자동 동기화는 별도 워커가 실행 중일 때만 작동합니다. 전임자가 검토한 뒤 일정에 등록하세요.')

    if mode=='내 PC 폴더 선택':
        st.markdown('#### 내 PC 폴더에서 가져오기')
        st.caption('폴더 선택 버튼으로 업무자료를 가져오세요. 하위 폴더도 함께 분석하며, 원본 파일을 수정하지 않습니다.')
        local_collection=st.text_input('이 자료들을 어떤 이름으로 보관할까요?',value='전임자 업무자료',key='local_collection')
        local_files=st.file_uploader('내 PC 폴더 선택 (하위 폴더 포함)',type=sorted(s[1:] for s in SUPPORTED),accept_multiple_files='directory',key='local_folder_upload')
        if local_files:
            try:
                validated=validate_uploaded_files([(f.name, f.getvalue()) for f in local_files])
                st.caption(f'선택된 분석 대상: {len(validated)}개 파일 · {sum(len(v) for _,v in validated):,} bytes')
                st.dataframe([{'경로':name,'크기(bytes)':len(data)} for name,data in validated[:200]],hide_index=True,use_container_width=True)
                if len(validated)>200:st.caption('목록은 200개까지만 표시합니다.')
            except Exception as exc:st.error(f'폴더 검증 오류: {exc}');validated=[]
            if st.button('선택한 폴더 읽고 초안 만들기',type='primary',disabled=not validated):
                try:
                    with st.spinner('선택한 폴더의 새 문서와 변경 문서를 분석하는 중입니다...'):
                        stats=sync_local_upload(validated,local_collection)
                    prepared, report = prepare_report(evidences_for(stats['evidence_ids']), use_ai_classification)
                    if use_ai_classification:
                        save_knowledge(prepared)
                    st.session_state.evidences=prepared
                    st.session_state.report=report
                    st.session_state.approved=False
                    st.session_state.pop('editor', None)
                    st.session_state['demo_session'] = False
                    st.session_state.pop('before_ai_classification', None)
                    st.success(f'신규·변경 {stats["changed"]}개 · 동일 {stats["unchanged"]}개 · 근거 {stats["new_evidences"]}개')
                    for msg in (stats['errors'] + stats.get('warnings', []))[:15]:st.warning(msg)
                except Exception as exc:st.error(f'자료 등록 실패: {exc}')
        st.markdown('**내 PC에서 등록한 자료 묶음**')
        folder_status=local_upload_status()
        if folder_status:st.dataframe(folder_status,hide_index=True,use_container_width=True)
        else:st.caption('아직 등록된 로컬 폴더 자료가 없습니다.')
        st.caption('동일 묶음 이름으로 다시 업로드하면 변경된 파일만 다시 분석합니다. 업로드에 포함되지 않은 파일은 실수로 삭제되지 않도록 기존 지식에서 자동 제거하지 않습니다.')

    if mode=='JupyterHub 서버 디렉터리':
        st.caption('폴더를 등록하면 인수인계서 확인 메뉴에서 초안을 볼 수 있어요.')
    uploaded=st.file_uploader('파일을 여러 개 선택하거나 ZIP 폴더를 넣으세요',type=sorted(s[1:] for s in SUPPORTED)+['zip'],accept_multiple_files=True) if mode=='개별 파일·ZIP 업로드' else []
    if mode=='개별 파일·ZIP 업로드':
        st.caption('ZIP 안의 지원 형식 파일도 분석합니다. 원본 파일은 수정하지 않습니다.')

    if mode=='개별 파일·ZIP 업로드' and st.button('선택한 자료로 초안 만들기',type='primary',disabled=not uploaded):
        from local_folder import collect_uploads
        # Same limits as folder upload; duplicates are read once; every skipped file is named with a reason.
        files,excluded=collect_uploads([(item.name,item.getvalue()) for item in uploaded or []])
        excluded_logs=[f'건너뜀: {name} ({reason})' for name,reason in excluded]
        if excluded:
            st.warning(f'{len(excluded)}개 파일은 넣지 않았습니다(크기·개수 제한, 중복, 지원하지 않는 형식 등). 아래 ‘파일별 처리 내역’에서 파일과 사유를 확인하세요.')
        if not files:
            st.session_state.logs=excluded_logs
            st.error('읽을 수 있는 문서가 없습니다.')
        else:
            ev,logs=extract(files)
            st.session_state.logs=excluded_logs+logs
            if ev:
                prepared, report = prepare_report(ev, use_ai_classification)
                st.session_state.evidences=prepared
                st.session_state.report=report;st.session_state.approved=False
                st.session_state.pop('editor', None)
                st.session_state['demo_session'] = False
                st.session_state.pop('before_ai_classification', None)
                st.success(f'{len(files)}개 입력 문서에서 {len(ev)}개 근거를 추출했습니다.')
                if any(msg.startswith('오류:') for msg in logs):
                    st.warning('일부 문서는 분석하지 못했습니다. 파일별 처리 내역을 확인하세요.')
                show_protected(logs)
                if any(msg.startswith('경고:') for msg in logs):
                    st.warning('일부 파일에 확인할 점이 있습니다(한글 문서 표의 대체 처리, 메일 첨부를 읽지 못함 등). 아래 파일별 처리 내역을 확인하세요.')
            else:
                st.error('문서에서 근거를 추출하지 못했습니다. 파일별 처리 내역을 확인하세요. 이전 분석 결과는 유지합니다.')
                show_protected(logs)
    if st.session_state.logs:
        with st.expander('파일별 처리 내역'):
            for msg in st.session_state.logs:st.text(msg)
    if st.session_state.report:
        st.success('인수인계서 초안이 준비되어 있어요. 다음 화면에서 내용을 확인해 주세요.')
        st.button('다음: 인수인계서 확인', on_click=go_to, args=(PAGES[2],), type='primary')


if page == PAGES[2]:
    section_heading('02', '다음 담당자에게 전할 내용을 확인하세요', '초안을 수정한 뒤 원문과 대조하고, 파일로 내려받아 전달하세요.')
    # One clear next step for first-time users, then the result, then optional tools.
    if st.session_state.get('_deferred_message'):
        st.success(st.session_state.pop('_deferred_message'))
    if not st.session_state.evidences:
        st.info('**지금 할 일:** 아직 자료가 없어요. 왼쪽 **① 자료 넣기**에서 파일이나 폴더를 넣거나, 홈에서 **예시자료로 체험하기**를 눌러 보세요.')
    elif st.session_state.approved and st.session_state.get('editor', st.session_state.report) == st.session_state.report:
        st.success('**지금 할 일:** 확인을 마쳤어요. **출처 확인·파일 받기** 탭에서 인수인계서(HWPX·DOCX)를 내려받아 후임자에게 전달하세요.')
    else:
        st.info('**지금 할 일:** ① **한 장 요약**으로 할 일·협의할 사람·현안을 훑어보고 → ② **내용 확인·수정**에서 고친 뒤 **확인 완료**를 누르고 → ③ **출처 확인·파일 받기**에서 내려받으세요.')
    if st.session_state.evidences:
        st.caption('탭 안내 · 전임자: 한 장 요약 → 내용 확인·수정 → 업무 길잡이(보충 설명) / 후임자: 자료에 질문하기 → 출처 확인·파일 받기')
    # A key keeps the open tab when a save/confirm message above shifts the page (otherwise it jumps back to the first tab).
    brief,review,guide,ask,source=st.tabs(tab_labels(['한 장 요약', '내용 확인·수정', '업무 길잡이', '자료에 질문하기', '출처 확인·파일 받기']), key='handover_tabs')
    with brief:
        from brief_ui import render_handover_brief
        render_handover_brief()
    with guide:
        from work_guide_ui import render_work_guide
        render_work_guide()
    with review:
        if not st.session_state.report:st.info('아직 읽어 온 자료가 없어요. 왼쪽의 자료 가져오기에서 문서를 선택하고 초안을 만들어 주세요.')
        else:
            from engine import draft_coverage, DRAFT_PER_CATEGORY, DRAFT_CHARS
            from handover_scope import valid_review
            review_state = st.session_state.get('scope_review')
            used = selected_evidences(st.session_state.evidences, review_state)
            if valid_review(st.session_state.evidences, review_state):
                st.success(f'**선별 적용:** 업무 ‘{review_state["scope"]}’ · 초안에 쓴 자료 {len(used)}/{len(st.session_state.evidences)}건')
            else:
                st.info(f'**전체 자료 대상:** 업무 범위를 고르지 않아 자료 {len(st.session_state.evidences)}건 전부로 초안을 만들었습니다. '
                        '여러 업무가 섞여 있다면 화면 아래 **초안 다듬기 → 업무 범위·자료 선별**에서 인수받을 업무만 고르세요.')
            coverage = draft_coverage([e for e in used])
            st.caption(f'자동 초안은 분류마다 최대 {DRAFT_PER_CATEGORY}건, 문장마다 {DRAFT_CHARS}자까지 담습니다 · 반영 {coverage["included"]}건'
                       + (f' · 분량 때문에 빠진 근거 {coverage["omitted"]}건' if coverage['omitted'] else '')
                       + (f' · 길어서 잘린 문장 {coverage["clipped"]}건' if coverage['clipped'] else '')
                       + ' — 빠지거나 잘린 원문도 ‘출처 확인·파일 받기’와 한 장 요약에서 그대로 볼 수 있습니다.')
            with st.expander('초안 고치는 방법 · 처음이라면 읽어 보세요'):
                st.markdown(
                    '- **글을 그대로 고치면 됩니다.** 틀린 날짜·이름을 바꾸고, 필요 없는 줄은 지우고, 빠진 내용은 새 줄로 적으세요.\n'
                    '- 줄 맨 앞 **`#`·`##`**은 제목, **`-`**는 항목 표시입니다. 그대로 두면 내보낸 문서에서 제목·목록이 됩니다.\n'
                    '- 줄 끝의 **[근거 3]** 같은 번호는 원문과 이어 주는 표시입니다. 어떤 파일의 어디인지는 편집창 아래 **근거 번호가 가리키는 원문**에서 봅니다. 지우지 않으면 내보낸 인수인계서에 ‘출처: 파일 · 위치’로 바뀌어 나오고, '
                    '그 줄에서 고친 날짜는 한 장 요약에도 ‘검토본 정정’으로 반영됩니다.\n'
                    '- 다 고쳤으면 **수정 내용 저장** → 확인란 체크 → **확인 완료로 표시** 순서로 누르세요. 저장하지 않고 다른 화면으로 가면 수정이 사라질 수 있습니다.')
            if 'editor' not in st.session_state:
                st.session_state['editor'] = st.session_state.report
            if st.session_state.get('editor_view_source') != st.session_state['editor'] or 'editor_view' not in st.session_state:
                st.session_state['editor_view'] = source_refs.to_display(st.session_state['editor'], st.session_state.evidences)
                st.session_state['editor_view_source'] = st.session_state['editor']
            shown=st.text_area('인수인계 초안 편집',height=520,key='editor_view',
                               help='줄 끝의 [근거 3] 같은 번호는 원문과 이어 주는 표시입니다. 아래 ‘근거 번호가 가리키는 원문’에서 파일과 위치를 확인하세요.')
            changed=source_refs.to_storage(shown, st.session_state.evidences)
            st.session_state['editor']=changed
            st.session_state['editor_view_source']=changed
            cited=source_refs.used_numbers(shown, st.session_state.evidences)
            if cited:
                with st.expander(f'근거 번호가 가리키는 원문 · {len(cited)}건'):
                    st.dataframe([{'근거': f'근거 {n}', '파일': source_refs.file_name(e), '위치': source_refs.short_location(e.location),
                                   '내용': e.text[:80] + ('…' if len(e.text) > 80 else '')} for n, e in cited],
                                 hide_index=True, width='stretch')
            if st.button('수정 내용 저장'):
                try:
                    if not st.session_state.get('demo_session', False):
                        save_handover(changed, st.session_state.evidences, scope_review=st.session_state.get('scope_review'))
                    st.session_state.report=changed
                    st.session_state.approved=False
                    # Redraw so the 'what to do now' guide and status above reflect the save at once.
                    st.session_state['_deferred_message']=('체험 수정 내용을 이번 세션에 저장했습니다.' if st.session_state.get('demo_session', False) else '이 PC에 저장했습니다. 앱을 다시 열어도 이어서 확인할 수 있어요.')
                    st.rerun()
                except (OSError, sqlite3.Error, ValueError):
                    st.error('저장하지 못했습니다. 디스크 여유와 데이터 폴더 권한을 확인하세요. 편집 내용은 현재 화면에 유지됩니다.')
            confirmed=st.checkbox('근거와 최신 상태를 확인했으며 후임자에게 전달할 내용임을 확인합니다.')
            if st.button('확인 완료로 표시',disabled=not confirmed):
                try:
                    if not st.session_state.get('demo_session', False):
                        save_handover(changed, st.session_state.evidences, approved=True, scope_review=st.session_state.get('scope_review'))
                    st.session_state.report=changed
                    st.session_state.approved=True
                    st.session_state['_deferred_message']='확인 완료로 표시했습니다. ‘출처 확인·파일 받기’에서 내려받아 전달하세요.'
                    st.rerun()
                except (OSError, sqlite3.Error, ValueError):
                    st.error('확인 상태를 저장하지 못했습니다. 데이터 폴더 권한과 디스크 여유를 확인하세요.')
            if changed != st.session_state.report:
                st.warning('저장하지 않은 수정 내용이 있습니다. 다른 메뉴로 이동하기 전에 수정 내용을 저장해 주세요.')
            st.write('검토 상태:', '수정 중 · 다시 확인 필요' if changed != st.session_state.report else '전임자 승인 완료' if st.session_state.approved else '검토 전 / 수정 중')
    with ask:
        if not st.session_state.evidences:st.info('아직 읽어 온 자료가 없어요. 왼쪽의 자료 가져오기에서 문서를 선택하고 초안을 만들어 주세요.')
        else:
            selected_count = len(selected_evidences(st.session_state.evidences, st.session_state.get('scope_review')))
            st.caption(f'질문에 사용할 근거: {selected_count}/{len(st.session_state.evidences)}건 · 반영한 선별 결과 기준')
            quick_asked = False
            if st.session_state.get('demo_session', False):
                st.caption('아래 질문을 눌러 보세요. 답변에 어떤 문서 내용이 쓰였는지도 확인할 수 있어요.')
                for question in DEMO_QUESTIONS:
                    if st.button(question):
                        st.session_state['handover_question'] = question
                        quick_asked = True
            query=st.text_input('질문 입력',placeholder='예: 제출 마감과 준비할 자료는?', key='handover_question')
            requested = st.button('자료에서 답 찾아보기')
            if (requested or quick_asked) and query.strip():
                show_answer(query, selected_evidences(st.session_state.evidences, st.session_state.get('scope_review')),
                            numbered=st.session_state.evidences)
    with source:
        if not st.session_state.evidences:st.info('아직 읽어 온 자료가 없어요. 왼쪽의 자료 가져오기에서 문서를 선택하고 초안을 만들어 주세요.')
        else:
            included_sources = selected_evidences(st.session_state.evidences, st.session_state.get('scope_review'))
            st.metric('질문에 사용할 문서 근거',len(included_sources))
            st.caption(f'원문 조회는 제외 후보를 포함한 전체 {len(st.session_state.evidences)}건을 제공합니다. 근거 JSON은 포함한 항목만, 전체 패키지는 모든 원문 근거와 선별 내역을 담습니다.')
            numbers=source_refs.numbering(st.session_state.evidences)
            by_id={e.id:e for e in st.session_state.evidences}
            selection=st.selectbox('원문 내용을 확인할 근거 · 편집창의 [근거 N]과 같은 번호',[e.id for e in st.session_state.evidences],
                                   format_func=lambda ident:f'{source_refs.label(by_id[ident],numbers)} · {by_id[ident].text[:40]}'+('…' if len(by_id[ident].text)>40 else ''))
            match=by_id[selection]
            st.markdown(f'**근거 {numbers[match.id]}** · **파일:** {match.filename}  \n**위치:** {match.location}  \n**분류:** {match.category}')
            st.write(match.text)
            from work_guide import context_key as guide_context_key
            from assistant_core import list_guide_notes
            note_context = guide_context_key(included_sources)
            if st.session_state.get('demo_session', False):
                predecessor_notes = st.session_state.get('demo_guide_notes', {}).get(note_context, [])
                predecessor_history = predecessor_notes
            else:
                predecessor_notes = list_guide_notes(note_context)
                predecessor_history = list_guide_notes(note_context, history=True)
            st.divider()
            from export_ui import render_export, masked_package
            render_export(st.session_state.report, st.session_state.evidences, st.session_state.get('scope_review'), predecessor_notes)
            st.divider()
            st.markdown('#### 데이터 내려받기')
            evidence_payload = masked_package(json.loads(evidences_json(included_sources)), st.session_state.get('export_mask', True))
            st.download_button('근거 JSON 다운로드',json.dumps(evidence_payload,ensure_ascii=False,indent=2),'workbaton_evidence.json',mime='application/json')
            from handover_package import build_package, package_bytes
            try:   # never offer a package the receiving PC could not import
                payload=build_package(st.session_state.report, st.session_state.evidences, st.session_state.get('scope_review'),
                                      st.session_state.approved, predecessor_notes, predecessor_history)
                package_data=package_bytes(masked_package(payload, st.session_state.get('export_mask', True)))
            except ValueError as exc:
                package_data=None
                st.error(str(exc))
            st.caption('전체 패키지에는 인수인계서, 모든 원문 근거, 업무 선별 내역, 전임자 보충 설명과 수정 이력이 들어갑니다. 후임자는 ① 자료 넣기의 **받은 인수인계 이어받기**로 다른 PC에서 그대로 이어서 작업합니다(원본 파일은 포함되지 않음). 위의 ‘개인정보 가리기’ 선택이 근거 JSON과 전체 패키지의 모든 항목(파일명·질문·작성자 포함)에 함께 적용됩니다.')
            if package_data is not None:
                st.download_button('전체 인수인계 패키지 JSON 다운로드',package_data,'workbaton_package.json',mime='application/json')

    if st.session_state.evidences:
        st.markdown('#### 초안 다듬기 · 선택')
        st.caption('여러 업무가 섞인 자료라면 인수받을 업무만 고르거나, 내장 AI로 다시 분류할 수 있어요. 필요할 때만 쓰면 됩니다.')
        render_scope_review()
        st.caption('현재 초안 분류: ' + st.session_state.get('classification_method', '저장된 분류 또는 규칙 분류') + ' · 인수인계서는 분류별 원문 발췌로 구성됩니다.')
        with st.expander('내장 AI로 문서 분류·초안 정리'):
            st.write('문서 내용을 AI가 읽고 일정·현안·담당·절차로 다시 분류해 초안을 구성합니다. 기존 수정 내용은 되돌릴 수 있도록 임시 보관합니다.')
            st.caption(f'분류할 문서 내용 {len(st.session_state.evidences)}건 · CPU 처리 · 자료가 많을수록 시간이 걸립니다.')
            classification_options('review_classification_strategy')
            editing = st.session_state.get('editor', st.session_state.report)
            unsaved = editing != st.session_state.report
            discard_ok = True
            if unsaved:
                st.warning('‘내용 확인·수정’에 저장하지 않은 수정 내용이 있습니다. 먼저 **수정 내용 저장**을 누르는 것을 권합니다. '
                           '그대로 다시 분류해도 수정 중이던 내용은 ‘AI 분류 이전으로 되돌리기’로 되살릴 수 있습니다.')
                discard_ok = st.checkbox('저장하지 않은 수정 내용이 새 초안으로 바뀌는 것을 이해했습니다.', key='reclassify_unsaved_ok')
            if st.button('내장 AI로 분류하고 초안 정리', disabled=not local_ready or not discard_ok or not selected_evidences(st.session_state.evidences, st.session_state.get('scope_review'))):
                try:
                    classified, method = run_classification(st.session_state.evidences, 'review_classification_strategy')
                    # Keep the text being edited (saved or not) so undo restores exactly what the user had.
                    before = (st.session_state.evidences, st.session_state.report, st.session_state.approved,
                              st.session_state.get('classification_method', '규칙 분류'), editing)
                    defer_state({'before_ai_classification': before, 'evidences': classified, 'classification_method': method,
                                 'report': scoped_draft(classified, st.session_state.get('scope_review')), 'approved': False},
                                pops=('editor',), message='내장 AI 분류를 반영했습니다. 위의 한 장 요약과 내용 확인·수정에서 검토하세요.')
                except AIError as exc:
                    st.error(str(exc))
            if 'before_ai_classification' in st.session_state and st.button('AI 분류 이전으로 되돌리기'):
                previous = st.session_state['before_ai_classification']
                restored = {'evidences': previous[0], 'report': previous[1], 'approved': previous[2], 'classification_method': previous[3]}
                if len(previous) > 4:
                    restored['editor'] = previous[4]          # unsaved edits come back too
                defer_state(restored, pops=('before_ai_classification', 'reclassify_unsaved_ok') + (() if len(previous) > 4 else ('editor',)),
                            message='이전 분류와 수정 중이던 내용을 복원했습니다.' + (' 저장하지 않은 내용이므로 확인 후 수정 내용 저장을 눌러 주세요.' if len(previous) > 4 and previous[4] != previous[1] else ''))

if page == PAGES[3]:
    # 해빈살려: persistent local-first assistant workflows

    section_heading('03', '매일의 업무도 함께 챙겨요', '자료를 보관해 다시 찾아보고, 업무 일정을 등록해 알림과 보고서 초안을 준비하세요.')

    kb, schedule, assistant, automatic = st.tabs(tab_labels(['보관한 자료', '업무 일정', '알림·보고서', '마감 확인']), key='assistant_tabs')
    with kb:
        st.write('자료를 이 PC에 저장하면 앱을 다시 열어도 찾아볼 수 있어요. 폴더로 가져온 자료는 이미 저장되어 있습니다.')
        if st.button('지금 분석한 자료를 이 PC에 저장', disabled=not st.session_state.evidences):
            n=save_knowledge(st.session_state.evidences)
            st.success(f'총 {n}개 근거를 지식베이스에 보존했습니다.')
        permanent=load_knowledge()
        st.metric('보관한 문서 내용',len(permanent))
        if permanent:
            q=st.text_input('저장된 업무자료 검색',key='kb_query')
            if st.button('보관한 자료에서 답 찾아보기') and q.strip():
                show_answer(q, permanent)
        st.caption('업무지식은 검색을 위해 보관하며 모델을 재학습시키지 않습니다. 현재 단일 사용자 버전으로, 다중 사용자 인증·접근권한은 미구현입니다.')

    with schedule:
        st.markdown('#### 문서에서 일정 후보 추출')
        reference_year = st.number_input('연도 없는 일정의 검토 기준연도', min_value=1900, max_value=2200, value=date.today().year, key='candidate_reference_year')
        selected_month = st.selectbox('할 일을 확인할 월', ['전체'] + list(range(1,13)), format_func=lambda value: value if value == '전체' else f'{value}월', key='candidate_month')
        reference = date(int(reference_year), date.today().month if selected_month == '전체' else selected_month, 1)
        schedule_pool=st.session_state.evidences or load_knowledge()
        pool_by_id={e.id:e for e in schedule_pool}
        pool_numbers=source_refs.numbering(schedule_pool)
        REPEAT_KO={'none':'한 번','yearly':'매년','monthly':'매월'}
        def source_of(ident):
            return source_refs.label(pool_by_id[ident],pool_numbers) if ident in pool_by_id else ('자료 확인 필요' if ident else '')
        candidates=extract_candidate_tasks(schedule_pool, reference_date=reference, reference_year=int(reference_year), month=None if selected_month == '전체' else selected_month)
        if candidates:
            names=[f'{x["due_date"] or "날짜 확인 필요"} · {x["title"][:75]}' for x in candidates]
            picked=st.selectbox('검토할 일정 후보',range(len(candidates)),format_func=lambda i:names[i])
            candidate=candidates[picked]
            st.caption(f'출처: {source_of(candidate["evidence_id"])} · 반복 추정: {REPEAT_KO.get(candidate["recurrence"], candidate["recurrence"])}')
            st.caption('날짜 적용 근거: ' + candidate['date_basis'])
            st.write(candidate['details'])
            if candidate['due_date'] is None:
                st.warning('원문 날짜·반복 회차를 확인한 뒤 아래에서 유효한 날짜로 직접 등록해 주세요. 월말로 자동 보정하지 않습니다.')
            if st.button('선택 후보를 일정 입력란에 반영', disabled=candidate['due_date'] is None):
                st.session_state['task_title_input']=candidate['title']
                st.session_state['task_detail_input']=candidate['details'] + '\n\n날짜 적용 근거: ' + candidate['date_basis']
                st.session_state['task_date_input']=date.fromisoformat(candidate['due_date'])
                st.session_state['task_repeat_input']=candidate['recurrence']
                st.session_state['task_evidence_input']=candidate['evidence_id']
                st.rerun()
        else:st.caption('선택한 월의 날짜 후보를 찾지 못했습니다. 연도 없는 월·일과 매월 N일도 검토하며, 필요하면 수동 등록할 수 있습니다.')
        evidence_options=['']+list(pool_by_id)
        if st.session_state.get('task_evidence_input') not in evidence_options:
            st.session_state['task_evidence_input']=''
        with st.form('task_form',clear_on_submit=False):
            name=st.text_input('업무명',key='task_title_input')
            detail=st.text_area('업무 내용/보고서 작성 목적',key='task_detail_input')
            due=st.date_input('최초 마감일',key='task_date_input',value=date.today())
            recurrence=st.selectbox('반복 주기',options=['none','yearly','monthly'],format_func=lambda s:{'none':'일회성','yearly':'매년','monthly':'매월'}[s],key='task_repeat_input')
            evid_id=st.selectbox('관련 자료 (선택)',evidence_options,key='task_evidence_input',
                                 format_func=lambda ident:'선택 안 함' if not ident else source_of(ident))
            submitted=st.form_submit_button('검토한 일정 등록',type='primary')
        if submitted:
            try:
                tid=add_task(name,detail,due,recurrence,evid_id or None)
                st.success(f'일정 #{tid}을 저장했어요. 마감 확인 탭에서 알림과 보고서를 준비할 수 있습니다.')
            except Exception as e:st.error(str(e))
        tasks=list_tasks()
        if tasks:
            st.dataframe([{'번호': t['id'], '업무': t['title'], '마감일': t['due_date'], '반복': {'none':'한 번', 'yearly':'매년', 'monthly':'매월'}.get(t['recurrence'], t['recurrence']), '상태': {'pending':'진행 중', 'done':'완료', 'cancelled':'중단'}.get(t['status'], t['status']), '관련 자료': source_of(t['evidence_id'])} for t in tasks],hide_index=True,use_container_width=True)
            selected=st.selectbox('완료/중단할 업무', [t['id'] for t in tasks],format_func=lambda i:next(t['title'] for t in tasks if t['id']==i))
            x,y=st.columns(2)
            if x.button('선택 업무 완료'):set_task_status(selected,'done');st.rerun()
            if y.button('선택 업무 중단'):set_task_status(selected,'cancelled');st.rerun()

    with assistant:
        st.markdown('#### 개인 업무 알림함')
        inbox=list_inbox()
        if inbox:
            st.dataframe([{'예정일': m['scheduled_for'], '알림 내용': m['body']} for m in inbox],hide_index=True,use_container_width=True)
        else:st.info('아직 알림이 없어요. 업무 일정을 등록한 다음, 마감 확인 탭에서 알림을 만들어 보세요.')
        st.markdown('#### 자동 생성 보고서 초안')
        reports=list_reports()
        if reports:
            report_labels = [str(r['id']) + ' · ' + r['title'] + ' · ' + {'draft': '검토 전', 'approved': '승인 완료'}.get(r['status'], r['status']) for r in reports]
            sel=st.selectbox('보고서 선택',range(len(reports)),format_func=lambda i:report_labels[i])
            report=reports[sel]
            edited=st.text_area('보고서 초안 편집',value=report['body'],height=420,key=f'report_{report["id"]}')
            col1,col2=st.columns(2)
            if col1.button('보고서 수정 저장'):
                update_report(report['id'],edited);st.success('검토 전 초안으로 저장했습니다.')
            st.download_button('DOCX 다운로드',export_report_docx(edited),file_name=f'bridge_report_{report["id"]}.docx',mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
            reviewer=st.text_input('승인자 표시명')
            confirmed=st.checkbox('자료와 수치를 확인했고, 이 내용의 승인 책임을 이해합니다.')
            if col2.button('검토 후 승인',disabled=not(confirmed and reviewer.strip())):
                update_report(report['id'],edited)
                approve_report(report['id'],reviewer)
                st.success('승인 기록을 저장했습니다. 외부 발송은 하지 않았습니다.')
        else:st.info('생성된 보고서가 없습니다. 보고서 생성 조건은 일정 마감일 당일입니다.')

    with automatic:
        import auto_check
        st.markdown('#### 다가오는 마감 확인하기')
        st.write('현재 날짜를 기준으로 7일 이내 마감 업무는 알림함에 추가하고, 마감일 당일에는 검토용 보고서 초안을 자동 생성합니다.')
        current=auto_check.interval_hours()
        chosen=st.radio('자동 확인',list(auto_check.INTERVALS),index=list(auto_check.INTERVALS).index(current),
                        format_func=auto_check.INTERVALS.get,horizontal=True,key='auto_check_interval',
                        help='해빈살려가 켜져 있는 동안 선택한 주기로 마감을 확인합니다. 앱을 켤 때도 한 번 확인합니다.')
        if chosen!=current:
            auto_check.set_interval(chosen)
            st.success('자동 확인 주기를 저장했습니다.' if chosen else '자동 확인을 껐습니다. 아래 버튼으로 직접 확인할 수 있습니다.')
        last=auto_check.state()
        if last.get('last_run'):
            when=last['last_run'].replace('T',' ')[:16]
            if last.get('error'):
                st.warning(f'마지막 자동 확인 {when} · 확인하지 못했습니다: {last["error"]}')
            else:
                result=last.get('result') or {}
                st.caption(f'마지막 확인 {when} · 새 알림 {result.get("new_reminders",0)}건 · 새 보고서 초안 {result.get("new_drafts",0)}건')
        upcoming=auto_check.next_run()
        st.caption((f'다음 자동 확인 예정: {upcoming:%Y-%m-%d %H:%M} 무렵' if upcoming else '자동 확인이 꺼져 있습니다.')
                   +' · 해빈살려가 켜져 있는 동안만 확인하며, 메일·메신저 발송이나 승인은 하지 않습니다. 같은 회차 보고서는 중복으로 만들지 않습니다.')
        if st.button('지금 마감 확인하고 알림 만들기',type='primary'):
            stats=auto_check.check_now()
            if stats is None:st.error(auto_check.state().get('error') or '마감 확인에 실패했습니다.')
            else:st.success(f'새 알림 {stats["new_reminders"]}건 · 새 보고서 초안 {stats["new_drafts"]}건')

    st.warning('대회 데모는 합성자료로만 진행하세요. 사용자의 승인 없이 메일·메신저를 발송하거나 외부 문서시스템에 등록하지 않습니다.')


if page == PAGES[4]:
    from file_search_ui import render_file_search
    try:
        render_file_search(prepare_report,
            lambda: st.session_state.update(_next_workspace_page=PAGES[2]))
    except (OSError, ValueError, sqlite3.Error) as exc:
        st.error(str(exc))


def chat_panel():
    """AI 도우미: a chat fixed to the right of every page (CSS: .st-key-wb_chat). It asks the open handover's
    included sources through show_answer, so answers carry the same citation checks and source list as
    '자료에 질문하기'. The history keeps each answer's text and the sources it used."""
    from assistant_icon import mascot_uri
    icon = mascot_uri()
    # The round baton button (closed state) and the panel title icon; the button keeps its text for screen readers.
    st.markdown(f'<style>.st-key-wb_chat_closed button{{background:url("{icon}") center 2px/80px auto no-repeat!important;}}</style>',
                unsafe_allow_html=True)
    if not st.session_state.setdefault('chat_open', True):
        with st.container(key='wb_chat_closed'):
            st.button('AI 도우미', key='chat_open_button', help='AI 도우미 열기 · 전임자 자료에 질문',
                      on_click=lambda: st.session_state.update(chat_open=True))
        return
    with st.container(key='wb_chat'):
        title, close = st.columns([5, 2], vertical_alignment='center')
        title.markdown(f'<div class="wb-chat-title"><img src="{icon}" alt=""/><span>AI 도우미</span></div>', unsafe_allow_html=True)
        close.button('닫기', key='chat_close_button', type='tertiary',
                     on_click=lambda: st.session_state.update(chat_open=False))
        evidences = st.session_state.evidences
        if not evidences:
            st.caption('전임자 자료를 넣으면, 어느 화면에서든 자료를 근거로 물어보고 답을 받을 수 있어요.')
            return
        included = selected_evidences(evidences, st.session_state.get('scope_review'))
        st.caption(f'전임자 자료 {len(included)}건에서 근거를 찾아 답합니다 · 답마다 출처 표시')
        history = st.session_state.setdefault('chat_history', [])
        messages = st.container(key='wb_chat_messages')   # conversation above (scrolls), the input box below it
        question = st.chat_input('전임자 자료에 물어보기', key='chat_question')
        with messages:
            for item in history[-4:]:
                with st.chat_message('user'):
                    st.write(item['q'])
                with st.chat_message('assistant'):
                    st.markdown(item['a'])
                    if item['sources']:
                        st.caption('출처: ' + ' · '.join(item['sources']))
            if not history and not question:
                st.caption('예: “3월에 할 일은?”, “강사 섭외는 누구와 협의하나요?”')
        if question and question.strip():
            with messages, st.chat_message('user'):
                st.write(question)
            with messages, st.chat_message('assistant'):
                result, hits = show_answer(question, included, numbered=evidences, compact=True)
            numbers = source_refs.numbering(evidences)
            history.append({'q': question, 'a': source_refs.readable_ids(result, evidences),
                            'sources': [source_refs.label(e, numbers) for e in hits[:2]]})


chat_panel()

with dashboard_slot:
    workspace_header(st.session_state.evidences, st.session_state.approved and st.session_state.get('editor', st.session_state.report) == st.session_state.report,
                     len(load_knowledge()), list_tasks(), list_reports(), ai_mode,
                     show_overview=page in (PAGES[1], PAGES[2], PAGES[3]), current_page=page, local_ready=local_ready,
                     show_summary=page == PAGES[3])
footer()
