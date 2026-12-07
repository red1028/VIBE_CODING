"""'데이터 관리' dialog: what is stored on this PC, start a new handover, or reset everything."""
import streamlit as st

import data_admin


@st.dialog('데이터 관리', width='large')
def data_dialog():
    st.write('해빈살려가 이 PC에 저장한 내용입니다. 원본 문서, 기관 설정·서식 견본, AI 모델 파일은 여기서 지우지 않습니다.')
    try:
        rows = data_admin.summary()
    except Exception as exc:        # a damaged or locked database must not hide the dialog
        rows = []
        st.warning(f'저장 내용을 읽지 못했습니다 ({type(exc).__name__}).')
    if rows:
        st.dataframe([{'저장 내용': label, '건수': count} for label, count in rows], hide_index=True, width='stretch')
    st.caption(f'저장 위치: {data_admin.data_dir()}')
    keep = st.checkbox('지우기 전에 백업 남기기 (권장 — 백업에도 원문이 들어 있으니 필요 없으면 백업 폴더를 지우세요)',
                       value=True, key='data_backup_first')

    with st.container(border=True):
        st.markdown('**새 인수인계 시작**')
        st.caption('저장한 인수인계서와 전임자 보충 설명만 지웁니다. 보관한 자료·일정·내 PC 파일 찾기 색인은 그대로 둡니다.')
        sure = st.checkbox('지금 인수인계서와 보충 설명을 지우는 것에 동의합니다.', key='data_new_ok')
        if st.button('새 인수인계 시작', key='data_new', disabled=not sure):
            saved = data_admin.start_new_handover(keep_backup=keep)
            _done('새 인수인계를 시작합니다. 이전 인수인계서와 보충 설명을 지웠습니다.', saved)

    with st.container(border=True):
        st.markdown('**전체 초기화**')
        st.caption('이 PC의 해빈살려 업무 데이터를 모두 지웁니다: 인수인계서, 보충 설명, 보관한 자료, 일정·알림·보고서, '
                   '등록한 폴더와 내 PC 파일 찾기 색인. 다른 사람에게 PC를 넘기기 전이나 처음부터 다시 할 때 쓰세요.')
        typed = st.text_input('확인을 위해 ‘초기화’라고 입력하세요', key='data_reset_word')
        if st.button('전체 초기화', key='data_reset', type='primary', disabled=typed.strip() != '초기화'):
            try:
                saved = data_admin.reset_all(keep_backup=keep)
            except ValueError as exc:
                st.error(str(exc))
            else:
                _done('전체 초기화를 마쳤습니다. 이 PC에 저장된 업무 데이터를 모두 지웠습니다.', saved)


def _done(message, saved):
    data_admin.clear_session(st.session_state)
    st.session_state['_data_notice'] = message + (f' 백업: {saved}' if saved else ' 백업은 남기지 않았습니다.')
    st.session_state['_next_workspace_page'] = '처음 오셨나요?'
    st.rerun()


def data_button():
    notice = st.session_state.pop('_data_notice', None)
    if notice:
        st.success(notice)
    if st.button('데이터 관리', key='open_data_dialog', width='stretch',
                 help='저장된 내용 보기 · 새 인수인계 시작 · 전체 초기화'):
        data_dialog()
