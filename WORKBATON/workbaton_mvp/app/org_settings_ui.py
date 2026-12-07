"""기관 설정 dialog: adapt the shared tool to each organization without code changes."""
import streamlit as st
import org_settings
from work_guide import AREAS


@st.dialog('기관 설정', width='large')
def show_settings():
    settings = org_settings.load()
    st.caption('기관마다 다른 이름·서식·업무 분류를 이 PC에 저장합니다. 앱을 새 버전으로 바꿔도 유지됩니다.')
    with st.form('org_settings_form'):
        a, b = st.columns(2)
        org = a.text_input('기관명', value=settings['org'], max_chars=100, placeholder='예: ○○부')
        dept = b.text_input('부서', value=settings['dept'], max_chars=100, placeholder='예: 운영지원과')
        footer = st.text_input('인수인계서 꼬리말', value=settings['footer'], max_chars=100)
        mask_default = st.checkbox('내보낼 때 개인정보 가리기를 기본으로 켜기', value=settings['mask_default'])
        extra = st.text_area('추가 업무 분류어 · 쉼표로 구분', value=settings['extra_areas'], max_chars=300,
                             placeholder='예: 민원, 감사, 정보화, 재난안전',
                             help='기본 분류어(' + ', '.join(AREAS) + ')에 더해 업무 길잡이·인수인계서의 업무 묶음에 씁니다.')
        saved = st.form_submit_button('설정 저장', type='primary')
    if saved:
        try:
            org_settings.save({'org': org, 'dept': dept, 'footer': footer, 'mask_default': mask_default, 'extra_areas': extra})
            for key in ('export_dept', 'export_mask'):
                st.session_state.pop(key, None)      # new defaults apply to the export form
            st.success('기관 설정을 저장했습니다.')
        except (OSError, ValueError) as exc:
            st.error(str(exc))
    st.markdown('**기관 인수인계서 서식 견본 (HWPX · 선택)**')
    st.caption('기관에서 쓰는 인수인계서·보고서 HWPX를 올리면, 내보낼 때 그 서식(쪽 설정·글꼴·문단·표 모양)으로 내용을 채웁니다. '
               '견본이 없으면 공문서 보고서 서식을 씁니다. 견본의 내용은 쓰지 않고 서식만 씁니다.')
    if org_settings.has_template():
        st.info('서식 견본이 등록되어 있습니다.')
        if st.button('서식 견본 지우기', key='org_template_clear'):
            org_settings.clear_template()
            st.rerun()
    uploaded = st.file_uploader('HWPX 서식 견본 올리기', type=['hwpx'], key='org_template_upload')
    if uploaded is not None and st.button('이 파일을 서식 견본으로 등록', key='org_template_save'):
        try:
            org_settings.save_template(uploaded.getvalue())
            st.success('서식 견본을 등록했습니다. 인수인계서 내보내기에서 HWPX를 다시 만들어 주세요.')
        except (OSError, ValueError) as exc:
            st.error(str(exc))


def settings_button():
    st.button('기관 설정', key='open_org_settings', width='stretch',
              help='기관명·부서, 기관 서식 견본(HWPX), 개인정보 기본값, 업무 분류어')
    if st.session_state.get('open_org_settings'):
        show_settings()
