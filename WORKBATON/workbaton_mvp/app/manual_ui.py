"""In-app user manual. Single source: app/user_manual.md (bundled with the app folder)."""
from pathlib import Path
import streamlit as st

MANUAL = Path(__file__).with_name('user_manual.md')


def manual_text():
    try:
        return MANUAL.read_text(encoding='utf-8')
    except OSError:
        return '# 해빈살려 사용 설명서\n\n설명서 파일을 찾지 못했습니다. 배포본의 app/user_manual.md를 확인해 주세요.'


@st.dialog('해빈살려 사용 설명서', width='large')
def show_manual():
    text = manual_text()
    st.download_button('설명서 내려받기 (Markdown)', text, '해빈살려_사용설명서.md', key='manual_download')
    st.markdown(text)


def manual_button():
    st.button('사용 설명서', on_click=None, key='open_manual', width='stretch',
              help='기능별 사용 방법, 예시자료 체험 순서, 자주 묻는 질문')
    if st.session_state.get('open_manual'):
        show_manual()
