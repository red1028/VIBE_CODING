"""Export the official-style handover document (HWPX / DOCX / Markdown)."""
from datetime import date
import hashlib
import json
import streamlit as st
from handover_brief import mask
from handover_export import hwpx_options, hwpx_status, official_markdown, pii_summary, to_docx, to_hwpx
import org_settings

FORMATS = ('HWPX', 'DOCX', 'Markdown')
MIME = {'HWPX': 'application/hwp+zip',
        'DOCX': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'Markdown': 'text/markdown'}
SUFFIX = {'HWPX': 'hwpx', 'DOCX': 'docx', 'Markdown': 'md'}


def _make_hwpx(manuscript, digest, options, hide):
    try:
        data, warnings = to_hwpx(manuscript, options, mask_pii=hide)
    except ValueError as exc:
        st.session_state['export_hwpx_error'] = str(exc)
        return
    st.session_state['export_hwpx'] = {'digest': digest, 'data': data, 'warnings': warnings}
    st.session_state.pop('export_hwpx_error', None)


def render_export(report, evidences, scope_review, notes):
    settings = org_settings.load()
    st.markdown('#### 인수인계서 내보내기')
    st.caption('공무원 인수인계서 양식(기본 정보·한눈에 보기·인계자 검토본·보충 설명·관련 자료·서명란)으로 만듭니다.')
    available, reason = hwpx_status()
    format_choice = st.radio('파일 형식', FORMATS, index=0 if available else 1, horizontal=True, key='export_format',
                             format_func=lambda f: {'HWPX': 'HWPX · 한글', 'DOCX': 'DOCX · 워드', 'Markdown': 'Markdown · 원본'}[f])
    with st.expander('문서 정보 · 서명란에 들어갈 이름', expanded=False):
        a, b = st.columns(2)
        dept = a.text_input('소속', key='export_dept', value=org_settings.org_label(settings), placeholder='예: ○○과')
        scope = b.text_input('인수인계 업무', key='export_scope', value=(scope_review or {}).get('scope', '') if scope_review else '',
                             placeholder='비우면 업무 범위 선별 값 또는 ‘자료 전체’')
        c, d, e = st.columns(3)
        giver = c.text_input('인계자', key='export_giver')
        receiver = d.text_input('인수자', key='export_receiver')
        witness = e.text_input('확인자', key='export_witness')
    found = pii_summary(evidences, report)
    hide = st.checkbox('개인정보 가리기 (주민등록번호·휴대전화·전화·전자우편)', value=settings['mask_default'], key='export_mask')
    if found:
        st.caption('자료에서 찾은 개인정보 후보: ' + ', '.join(f'{k} {v}건' for k, v in found.items())
                   + (' · 내보내는 파일에서 가립니다.' if hide else ' · 가리지 않고 그대로 내보냅니다.'))
    manuscript = official_markdown(report, evidences, scope_review, notes,
                                   meta={'dept': dept, 'scope': scope, 'giver': giver, 'receiver': receiver, 'witness': witness},
                                   today=date.today(), mask_pii=hide)
    name = f'업무인수인계서_{date.today():%Y%m%d}.{SUFFIX[format_choice]}'
    if format_choice == 'Markdown':
        st.download_button('인수인계서 내려받기 (Markdown)', manuscript, name, mime=MIME['Markdown'], key='export_md')
    elif format_choice == 'DOCX':
        st.download_button('인수인계서 내려받기 (DOCX)', to_docx(manuscript), name, mime=MIME['DOCX'], key='export_docx')
    else:
        if not available:
            st.warning(reason)
            return
        options = hwpx_options(settings)
        template = org_settings.template_path()
        stamp = f'{template.stat().st_mtime_ns}' if org_settings.has_template() else ''
        digest = hashlib.sha256((manuscript + json.dumps(options, sort_keys=True) + stamp + str(hide)).encode('utf-8')).hexdigest()
        ready = st.session_state.get('export_hwpx')
        if ready and ready['digest'] == digest:
            st.download_button('인수인계서 내려받기 (HWPX)', ready['data'], name, mime=MIME['HWPX'], key='export_hwpx_download')
            st.caption(('기관 서식 견본으로' if 'templatePath' in options else '공문서 보고서 서식(함초롬바탕)으로')
                       + ' 만들었고 HWPX 구조 검사를 통과했습니다.')
            if hide:
                st.caption('최종 HWPX 파일의 본문·머리말·꼬리말·미리보기 글자까지 개인정보를 검사해 가렸습니다.')
            for warning in ready.get('warnings', [])[:3]:
                if warning.startswith('이미지'):
                    st.warning(warning)
                else:
                    st.caption('서식 참고: ' + warning)
        else:
            st.button('HWPX 파일 만들기', on_click=_make_hwpx, args=(manuscript, digest, options, hide), key='export_hwpx_make',
                      help='내용이나 문서 정보를 바꾸면 다시 만들어야 합니다.')
        if st.session_state.get('export_hwpx_error'):
            st.error(st.session_state['export_hwpx_error'])


def mask_deep(value):
    """Mask every string anywhere in a JSON-like structure (text, file names, questions,
    authors, selection reasons...), so no field is missed when fields are added later."""
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [mask_deep(v) for v in value]
    if isinstance(value, dict):
        return {k: mask_deep(v) for k, v in value.items()}
    return value


def masked_package(payload, hide):
    """Apply the same masking to the full JSON package when requested."""
    return mask_deep(payload) if hide else payload
