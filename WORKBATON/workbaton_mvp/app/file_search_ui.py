"""Local file discovery, content search, and handover selection UI."""
from pathlib import Path
import sqlite3
import streamlit as st

from ai_provider import AIError
from demo import sample_documents
from engine import extract
from file_index import (database_path, scan_folder, index_contents, list_roots,
                        search_files, indexed_evidences, files_for_handover, retry_errors, forget_root)
from local_ai import inference_stats
from folder_picker import pick_folder
from index_jobs import JOBS

STATUS = {'pending':'본문 색인 대기','indexed':'본문 검색 가능','name_only':'파일명 검색',
          'no_text':'본문 글자 없음','error':'본문 읽기 실패'}


def _choose_folder():
    try:
        selected=pick_folder(st.session_state.get('pc_folder_path'))
        if selected:
            st.session_state['pc_folder_path']=selected
            st.session_state.pop('pc_picker_error',None)
    except ValueError as exc:
        st.session_state['pc_picker_error']=str(exc)


def _start_index(root, include_ocr=False):
    JOBS.start(root,include_ocr=include_ocr)


@st.fragment(run_every='2s')
def _index_progress():
    seen=st.session_state.setdefault('pc_seen_jobs',[])
    refresh=False
    for job in JOBS.snapshots():
        if job['state'] in ('queued','scanning','indexing'):
            phase={'queued':'순서 대기','scanning':'파일 목록 확인','indexing':'문서 본문 준비'}[job['state']]
            ratio=job['done']/max(job['total'],1) if job['state']=='indexing' else 0
            st.progress(min(ratio,1),text=f'{phase} · {job["done"]}/{job["total"]}개 · {job["root"]}')
            if st.button('본문 준비 중지',key='cancel_'+job['id']):JOBS.cancel(job['id'])
        elif job['id'] not in seen:
            seen.append(job['id']);refresh=True
            warnings=list(job['errors'])[:10]
            if job['metadata'] and not job['metadata']['complete']:
                warnings.insert(0,'폴더의 일부를 확인하지 못했습니다. 기존 목록을 보존했고, 읽을 수 있는 자료만 처리했습니다.')
            if job['state']=='error':warnings.insert(0,job.get('error','본문 준비 오류'))
            message={'done':'문서 본문 준비를 마쳤습니다. 검색 결과를 갱신했어요.',
                     'cancelled':'본문 준비를 중지했습니다. 처리한 자료는 유지되며 다음 실행에서 이어집니다.',
                     'error':'본문 준비를 완료하지 못했습니다. 아래 내용을 확인하세요.'}[job['state']]
            st.session_state['pc_index_feedback']={'message':message,'warnings':warnings}
    if refresh:
        params=st.session_state.get('pc_search_params')
        if params:
            try:st.session_state['pc_search_results']=search_files(**params)
            except (ValueError,sqlite3.Error):pass
        st.rerun()


def render_file_search(prepare_report, open_handover):
    feedback=st.session_state.pop('pc_index_feedback',None)
    if feedback:
        st.success(feedback['message'])
        for warning in feedback.get('warnings',[]):st.warning(warning)
    if st.session_state.get('pc_picker_error'):st.error(st.session_state['pc_picker_error'])
    st.write('어디에 뒀는지 기억나지 않는 자료를 파일명·폴더·본문으로 찾아, 인수인계할 자료로 골라 담으세요.')
    st.caption('등록한 폴더만 읽습니다. 원본 파일은 옮기거나 이름을 바꾸거나 지우지 않고, 검색용 목록만 이 PC에 만듭니다.')
    if st.button('예시 파일로 검색 체험'):
        root=database_path().parent/'file_search_demo'
        root.mkdir(parents=True,exist_ok=True)
        documents=sample_documents()
        for number,(name,data) in enumerate(documents):
            folder=root/('바탕화면_예시' if number%3==0 else '오래된_업무폴더' if number%3==1 else '내려받은_파일')
            folder.mkdir(exist_ok=True)
            path=folder/name
            if not path.exists():
                path.write_bytes(data)
        try:
            scan_folder(str(root.resolve()))
            index_contents(str(root.resolve()))
            st.session_state['pc_folder_path']=str(root.resolve())
            st.success(f'가상 파일 {len(documents)}개를 세 폴더에 나눠 준비했습니다. 구매 요청, 강사 섭외, 예산 집행으로 검색해 보세요.')
        except (OSError,ValueError,sqlite3.Error) as exc:
            st.error(str(exc))
    roots=list_roots()
    a,b,c,d=st.columns(4)
    a.metric('등록한 파일',sum(r['files'] for r in roots))
    b.metric('본문 검색 가능',sum(r['indexed'] for r in roots))
    c.metric('본문 준비 대기',sum(r['pending'] for r in roots))
    d.metric('파일명만 검색 가능',sum(r['name_only']+r['no_text']+r['errors'] for r in roots))
    _index_progress()
    if any(r['pending'] for r in roots):
        st.warning('본문 준비를 기다리는 문서가 있습니다. 완료 전에는 해당 파일의 본문 단어를 찾을 수 없어요.')
        if st.button('대기 중인 문서 본문 모두 준비하기'):
            for registered in roots:
                if registered['pending']:_start_index(registered['path'])
            st.rerun()
    from ui import tab_labels
    labels=tab_labels(['파일 찾기','검색할 폴더 등록·갱신'])
    # Nothing registered yet: open the tab where the first step (registering a folder) happens.
    find,manage=st.tabs(labels,default=labels[0] if roots else labels[1],key='file_search_tabs')
    with manage:
        st.write('**폴더 찾아보기**를 눌러 윈도우 폴더 창에서 고르거나, 아래 칸에 폴더 경로를 직접 입력하세요. 등록하면 파일 목록과 본문을 자동으로 준비합니다.')
        st.button('폴더 찾아보기…',on_click=_choose_folder,
                  help='앱이 실행 중인 PC에 폴더 선택 창이 열립니다. 로컬 PC에서 사용하는 기능입니다.')
        if 'pc_folder_path' not in st.session_state:
            st.session_state['pc_folder_path']=str(Path.home()/'Desktop')
        folder=st.text_input('검색할 폴더 경로',key='pc_folder_path',help='선택한 경로가 자동으로 들어옵니다. 직접 수정해도 됩니다.')
        include_ocr=st.checkbox('스캔 PDF도 OCR로 읽기 · 시간이 더 걸릴 수 있어요',value=False,key='pc_scan_ocr')
        if st.button('이 폴더 등록하고 본문 검색 준비',type='primary'):
            try:
                _start_index(folder,include_ocr)
                st.rerun()
            except (OSError,ValueError,sqlite3.Error) as exc:st.error(str(exc))
        if roots:
            selected_root=st.selectbox('관리할 등록 폴더',[r['path'] for r in roots],key='pc_manage_root')
            st.caption('본문 준비는 백그라운드에서 끝까지 진행됩니다. 화면의 진행 상태를 확인하며 준비된 파일부터 검색할 수 있습니다. 완료되면 마지막 검색 결과도 자동으로 갱신됩니다.')
            retry_ocr=st.checkbox('이 폴더의 PDF를 OCR 포함해 다시 읽기',value=False,key='pc_retry_ocr')
            if st.button('선택 폴더 새 파일 반영·본문 준비'):
                try:
                    _start_index(selected_root,retry_ocr);st.rerun()
                except (OSError,ValueError,sqlite3.Error) as exc:st.error(str(exc))
            if st.button('본문 읽기 실패한 문서 다시 준비하기'):
                try:
                    retry_errors(selected_root)
                    _start_index(selected_root,retry_ocr);st.rerun()
                except (OSError,ValueError,sqlite3.Error) as exc:st.error(str(exc))
            active=any(j['root']==selected_root and j['state'] in ('queued','scanning','indexing') for j in JOBS.snapshots())
            st.caption('등록 제외는 검색용 목록과 본문 색인만 제거합니다. 원본은 그대로이며 나중에 다시 등록할 수 있습니다.')
            if st.button('선택 폴더를 검색 목록에서 제외',disabled=active):
                forget_root(selected_root)
                st.session_state.pop('pc_search_results',None)
                st.session_state.pop('pc_search_query_used',None)
                st.session_state.pop('pc_search_params',None)
                st.rerun()
            st.dataframe([{'폴더':r['path'],'파일':r['files'],'본문 준비':r['indexed'],'대기':r['pending'],
                           '파일명 전용':r['name_only'],'본문 글자 없음':r['no_text'],'읽기 오류':r['errors'],
                           '목록 확인일':r['scanned_at']} for r in roots],hide_index=True,use_container_width=True)
        st.caption('본문 지원: TXT·MD·DOCX·XLSX·PPTX·HWP 5.x·HWPX·PDF·CSV·주요 텍스트/코드 형식. 파일당 15MB 이하, 앞 20만 자·PDF 최대 200쪽을 색인합니다. 스캔 PDF는 OCR 선택이 필요하고, PPTX의 이미지 글자는 읽지 않습니다.')
    with find:
        if not roots:
            st.info('먼저 예시 파일로 체험하거나 검색할 폴더 등록·갱신에서 자료 폴더를 등록하세요.')
        with st.form('pc_file_search_form'):
            query=st.text_input('파일명이나 문서 안에서 기억나는 단어',placeholder='예: 구매 요청, 교육 준비, 2026 정산',key='pc_file_query')
            names_only=st.checkbox('파일명·폴더 위치에서만 찾기',value=False)
            match_mode=st.selectbox('검색 방식',['any','all','phrase'],format_func=lambda v:{'any':'기억나는 단어 중 하나라도','all':'모든 단어가 있는 파일','phrase':'입력한 문구 그대로'}[v],key='pc_match_mode')
            scope=st.selectbox('검색할 폴더',['등록한 모든 폴더']+[r['path'] for r in roots])
            suffix=st.selectbox('파일 종류',['전체','.hwp','.hwpx','.pdf','.xlsx','.pptx','.docx','.txt','.md','.csv'])
            submitted=st.form_submit_button('내 PC 파일 검색',type='primary')
        if submitted:
            try:
                params={'query':query,'names_only':names_only,
                    'root':None if scope=='등록한 모든 폴더' else scope,
                    'suffix':None if suffix=='전체' else suffix,'match_mode':match_mode}
                st.session_state['pc_search_results']=search_files(**params)
                st.session_state['pc_search_params']=params
                st.session_state['pc_search_query_used']=query
            except (ValueError,sqlite3.Error) as exc:
                st.error(str(exc));st.session_state['pc_search_results']=[]
        results=st.session_state.get('pc_search_results',[])
        if 'pc_search_query_used' in st.session_state:
            st.caption(f'검색어: {st.session_state["pc_search_query_used"]} · 결과 최대 100개. 검색 방식에 따라 단어 일부·전체·문구를 찾습니다. 새 파일이나 수정 내용은 본문 준비·갱신 후 검색할 수 있습니다.')
            if not results:st.info('현재 검색 조건에 맞는 파일이 없습니다. 본문 준비 가능 수, 등록 폴더, 검색 방식, 파일명 전용 설정을 확인해 주세요. 기억나는 단어 한두 개로도 다시 찾아보세요.')
        if results:
            from file_index import annotate_results
            annotate_results(results)
            copies=sum(1 for r in results if r['same_content']>1)
            versioned=sum(1 for r in results if r['versions']>1)
            if copies or versioned:
                st.info(f'같은 내용의 복사본 {copies}개, 같은 문서의 다른 버전 후보 {versioned}개가 섞여 있습니다. '
                        '‘최신 버전’ 표시와 수정일을 보고 인수인계할 파일을 고르세요. 원본은 이동·삭제하지 않습니다.')
            st.dataframe([{'파일명':r['name'],'수정일':r['modified'],
                           '정리 참고':('같은 내용 '+str(r['same_content'])+'개' if r['same_content']>1 else '')
                                     +(' · ' if r['same_content']>1 and r['versions']>1 else '')
                                     +(('버전 '+str(r['versions'])+'개 중 '+('최신' if r['newest_version'] else '이전')) if r['versions']>1 else ''),
                           '위치':r['path'],'종류':r['suffix'],'상태':STATUS.get(r['status'],r['status']),
                           '본문 미리보기':r['excerpt'],'본문 범위':'일부만 색인' if r['truncated'] else '기본 한도 내'} for r in results],hide_index=True,use_container_width=True)
            lookup={r['id']:r for r in results}
            chosen=st.multiselect('자세히 보거나 인수인계할 파일 선택',options=list(lookup),
                format_func=lambda ident:lookup[ident]['name']+' · '+lookup[ident]['path'],max_selections=20,key='pc_chosen_files')
            if chosen:
                with st.expander('선택 파일의 정확한 위치와 본문 미리보기',expanded=True):
                    for ident in chosen:
                        row=lookup[ident]
                        st.text(row['name'])
                        st.code(row['path'],language='text')
                        st.text(row['excerpt'] or STATUS.get(row['status'],row['status']))
                        if row['detail']:st.caption(row['detail'])
                st.markdown('#### 선택한 문서에 질문하기')
                question=st.text_input('이 파일들에서 궁금한 내용',placeholder='예: 교육 준비에서 아직 확인할 일은?',key='pc_document_question')
                st.caption('이 질문은 내장 로컬 AI로만 처리합니다. 회사 AI 설정을 선택했더라도 외부 API로 전송하지 않습니다.')
                if st.button('선택 문서에 내장 AI로 질문'):
                    try:
                        if not question.strip():raise ValueError('질문을 입력하세요.')
                        evidence=indexed_evidences(chosen)
                        if not evidence:raise ValueError('선택한 파일의 본문 색인이 필요합니다. 폴더 등록·갱신에서 본문을 먼저 읽어 주세요.')
                        from ai_ui import stream_local_answer
                        text,hits=stream_local_answer(question,evidence,detail=st.session_state.get('local_answer_detail','brief'))
                        stats=inference_stats()
                        if stats:st.caption(f'답변 준비 {stats["total_seconds"]:.1f}초 · '+('준비된 AI 재사용' if stats['reused_model'] else '첫 모델 준비 시간 포함'))
                        from ai_ui import render_hits
                        render_hits(hits,evidence,title='답변의 문서 출처')
                    except (ValueError,OSError,sqlite3.Error) as exc:st.error(str(exc))
                st.markdown('#### 찾은 자료로 인수인계서 만들기')
                confirmed=True
                if st.session_state.get('report'):
                    confirmed=st.checkbox('현재 초안 대신 선택한 파일로 새 초안을 만들겠습니다. 필요한 수정본은 저장했습니다.',key='pc_replace_handover')
                use_ai=st.checkbox('가져온 자료를 내장 AI로 분류하기',value=True,key='pc_import_classify')
                if st.button('선택한 파일을 인수인계 자료로 가져오기',type='primary',disabled=not confirmed):
                    try:
                        files=files_for_handover(chosen)
                        with st.spinner('선택한 원본을 읽어 인수인계 자료를 준비합니다...'):
                            evidence,logs=extract(files)
                        if any(log.startswith('오류:') for log in logs):
                            for log in logs:st.warning(log)
                            raise ValueError('일부 파일을 읽지 못해 가져오기를 중단했습니다. 선택을 조정하세요. 이전 초안은 유지했습니다.')
                        if not evidence:raise ValueError('인수인계에 사용할 본문이 없습니다. 지원 형식을 확인하세요.')
                        prepared,report=prepare_report(evidence,use_ai)
                        st.session_state.update(evidences=prepared,report=report,approved=False,logs=logs,demo_session=False)
                        st.session_state.pop('editor',None)
                        st.session_state.pop('before_ai_classification',None)
                        open_handover()
                        st.rerun()
                    except (ValueError,OSError,sqlite3.Error) as exc:st.error(str(exc))
