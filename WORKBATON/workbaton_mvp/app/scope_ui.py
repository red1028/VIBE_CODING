"""Review scope suggestions while preserving all source evidence."""
from copy import deepcopy
import hashlib
import json
import streamlit as st
from ui import defer_state
from handover_scope import BUCKETS, suggest_scope, selected_evidences, scoped_draft, valid_review


def scope_form(namespace, review=False):
    settings = st.session_state.get('scope_settings', {})
    with st.form(f'{namespace}_scope_form'):
        scope = st.text_input('인수받을 업무', value=settings.get('scope', ''),
                             placeholder='예: 신입직원 교육 운영', key=f'{namespace}_scope')
        keywords = st.text_input('업무 핵심어 · 쉼표로 구분', value=settings.get('keywords', ''),
                                placeholder='예: 신입직원, 교육, 강의', key=f'{namespace}_keywords')
        exclusions = st.text_input('제외할 주제 · 선택', value=settings.get('exclusions', ''),
                                  placeholder='예: 동호회, 개인여행', key=f'{namespace}_exclusions')
        st.caption('핵심어·표현을 비교하는 로컬 규칙 방식입니다. 의미를 완전히 이해하거나 최신 문서를 확정하는 AI 판정은 아닙니다. 핵심·참고 자료를 기본 포함하며 나머지는 검토 후 포함할 수 있습니다.')
        submitted = st.form_submit_button('업무 범위로 분류 제안 만들기' if review else '이 업무 범위로 자료 선별하기')
    if submitted:
        settings = {'scope': scope.strip(), 'keywords': keywords, 'exclusions': exclusions}
        try:
            proposal = suggest_scope(st.session_state.evidences if review else [], **settings)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state['scope_settings'] = settings
            if review:
                st.session_state['scope_proposal'] = proposal
                st.session_state['scope_proposal_revision'] = st.session_state.get('scope_proposal_revision', 0) + 1
                st.success('분류 제안을 만들었습니다. 아래에서 분류·포함 여부를 확인한 뒤 초안에 반영하세요.')
            else:
                st.success('다음 자료 분석에 적용합니다. 원본과 전체 근거는 보존됩니다.')
    if not review and settings.get('scope'):
        st.caption('적용할 인수 업무: ' + settings['scope'])
        if st.button('업무 범위 선별 해제'):
            st.session_state.pop('scope_settings', None)
            st.rerun()


def render_scope_review():
    evidences = st.session_state.evidences
    applied = st.session_state.get('scope_review')
    applied_valid = valid_review(evidences, applied)
    # Collapsed by default: the handover result below is the primary content.
    with st.expander('업무 범위·자료 선별 · 선택' + (f' · 적용: {applied["scope"]}' if applied_valid else ''), expanded=bool(st.session_state.get('scope_proposal'))):
        st.write('업무가 섞인 자료에서 인수받을 내용을 골라 주세요. 파일 전체가 아닌 원문 내용 단위로 나누므로 같은 파일에서도 필요한 부분만 포함할 수 있습니다.')
        if applied_valid:
            st.success(f'현재 초안·질문 범위: {applied["scope"]} · 포함 {len(selected_evidences(evidences, applied))}/{len(evidences)}건')
        else:
            st.info('아직 업무 범위 기준으로 선별하지 않았습니다. 현재 초안·질문은 전체 자료를 대상으로 합니다.')
        scope_form('review', review=True)
        proposal = st.session_state.get('scope_proposal')
        if not valid_review(evidences, proposal):
            proposal = deepcopy(applied) if applied_valid else None
        if proposal is None:
            return
        by_id = {e.id: e for e in evidences}
        from source_refs import label, numbering, open_handover
        numbers = numbering(open_handover() or evidences)
        rows = [{'포함': item['include'], '분류': item['bucket'], '파일': by_id[item['id']].filename,
                 '위치': by_id[item['id']].location, '원문 발췌': by_id[item['id']].text[:180],
                 '제안 근거': item['reason'], '근거': f'근거 {numbers.get(item["id"], "?")}'} for item in proposal['items']]
        st.caption('핵심 인수자료: 이어받을 일 · 참고자료: 배경·이력 · 제외 후보: 중복·제외어 일치 · 확인 필요: 관련성·날짜 확인. 분류와 포함 여부는 각각 수정할 수 있습니다.')
        fingerprint = hashlib.sha256(json.dumps(proposal, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
        edited = st.data_editor(rows, hide_index=True, width='stretch',
                                key=f'scope_editor_{fingerprint}_{st.session_state.get("scope_proposal_revision", 0)}',
                                disabled=['파일', '위치', '원문 발췌', '제안 근거', '근거'],
                                column_config={'분류': st.column_config.SelectboxColumn(options=list(BUCKETS), required=True),
                                               '포함': st.column_config.CheckboxColumn(required=True)}, num_rows='fixed')
        counts = {bucket: sum(row['분류'] == bucket for row in edited) for bucket in BUCKETS}
        st.caption(' · '.join(f'{bucket} {counts[bucket]}건' for bucket in BUCKETS))
        st.write(f'초안·질문에 포함할 근거: {sum(bool(row["포함"]) for row in edited)} / {len(edited)}건')
        picked = st.selectbox('선별 근거 원문 확인', list(by_id),
                             format_func=lambda key: label(by_id[key], numbers), key='scope_source')
        st.text(by_id[picked].text)
        st.caption('분류표 수정은 아래 반영 버튼을 눌러야 초안·질문에 적용됩니다. 참고자료는 초안의 별도 항목에 정리합니다. 초안 본문은 기존과 같이 업무 분류별 최대 30건을 발췌합니다.')
        replace = st.checkbox('현재 초안과 편집 내용을 선별 결과로 다시 만드는 것에 동의합니다.', key=f'scope_replace_{fingerprint}')
        if st.button('선별 결과로 초안 다시 만들기', disabled=not replace or not any(row['포함'] for row in edited), type='primary'):
            state = deepcopy(proposal)
            # The table keeps the proposal's row order (fixed rows), so rows map back by position.
            edits = {item['id']: row for item, row in zip(proposal['items'], edited)}
            for item in state['items']:
                row = edits[item['id']]
                if item['bucket'] != row['분류'] or item['include'] != bool(row['포함']):
                    item['reason'] = '담당자 수정 · 최초 제안: ' + item['reason']
                item.update(bucket=row['분류'], include=bool(row['포함']))
            body = scoped_draft(evidences, state)
            st.session_state['before_scope_review'] = {
                'report': st.session_state.report, 'approved': st.session_state.approved,
                'scope_review': deepcopy(applied), 'editor': st.session_state.get('editor', st.session_state.report)}
            defer_state({'scope_review': state, 'scope_proposal': deepcopy(state), 'report': body, 'approved': False},
                        pops=('editor', 'before_ai_classification'),
                        message='선별 결과로 초안을 다시 만들었습니다. 위의 한 장 요약과 내용 확인·수정에서 확인하세요.')
        if st.session_state.get('before_scope_review') and st.button('선별 반영 전 초안으로 되돌리기'):
            previous = st.session_state.pop('before_scope_review')
            defer_state(previous, pops=('scope_proposal', 'before_ai_classification'), message='선별 반영 전 초안으로 되돌렸습니다.')
        st.caption('반영 후 ‘수정 내용 저장’ 또는 ‘확인 완료’를 누르면 선별 기준·포함 여부도 이 PC에 함께 보관됩니다. 원본 파일은 수정하거나 삭제하지 않습니다.')
