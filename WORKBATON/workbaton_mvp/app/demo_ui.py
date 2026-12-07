"""Guided walkthrough shown while the synthetic demo is open."""
from pathlib import Path
import streamlit as st
from demo import DEMO_SCOPE, DEMO_TOUR
from handover_scope import suggest_scope


def _try_scope():
    evidences = st.session_state.evidences
    st.session_state['scope_settings'] = dict(DEMO_SCOPE)
    # Show the criteria in the form fields too, so users see why items were classified.
    for field in ('scope', 'keywords', 'exclusions'):
        st.session_state[f'review_{field}'] = DEMO_SCOPE[field]
    st.session_state['scope_proposal'] = suggest_scope(evidences, **DEMO_SCOPE)
    st.session_state['scope_proposal_revision'] = st.session_state.get('scope_proposal_revision', 0) + 1
    st.session_state['demo_scope_tried'] = True


def render_demo_tour(on_finish):
    evidences = st.session_state.evidences
    files = sorted({e.filename for e in evidences})
    kinds = sorted({Path(name).suffix.lstrip('.').upper() for name in files})
    with st.container(border=True, key='demo_tour'):
        st.markdown(f'**예시자료로 체험 중** · 가상 업무자료 {len(files)}개({"·".join(kinds)}) · 실제 기관의 업무·일정이 아닙니다')
        st.caption('체험 중 입력한 내용은 이 PC에 저장하지 않습니다. 질문은 내장 AI 또는 문서 검색으로 처리하며 외부로 전송하지 않습니다.')
        with st.expander('체험 순서 보기 · 5단계'):
            for number, (feature, where, what) in enumerate(DEMO_TOUR, 1):
                st.markdown(f'**{number}. {feature}** — {where}  \n<span class="wb-brief-meta">{what}</span>', unsafe_allow_html=True)
        left, right = st.columns(2)
        left.button('예시 업무 범위로 선별해 보기', on_click=_try_scope, width='stretch',
                    help=f'업무: {DEMO_SCOPE["scope"]} · 핵심어: {DEMO_SCOPE["keywords"]} · 제외: {DEMO_SCOPE["exclusions"]}')
        right.button('체험 끝내고 내 자료 가져오기', on_click=on_finish, width='stretch')
        if st.session_state.pop('demo_scope_tried', False):
            st.success('화면 아래 ‘초안 다듬기’의 ‘업무 범위·자료 선별’에 분류 제안을 만들었습니다. 제외 후보·확인 필요 이유를 보고, 반영 버튼으로 초안에 적용해 보세요.')
        with st.expander(f'체험 자료 목록 {len(files)}개'):
            st.markdown('\n'.join(f'- {name}' for name in files))
