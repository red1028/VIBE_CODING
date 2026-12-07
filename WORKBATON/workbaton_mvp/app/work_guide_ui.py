"""First-day orientation, evidence-linked cards and predecessor interviews."""
import sqlite3
from datetime import date
import streamlit as st
from assistant_core import list_guide_notes, save_guide_note
from work_guide import build_guide, guide_markdown


def source_items(items):
    for evidence in items:
        st.text(evidence.text)
        from source_refs import numbering, open_handover, where
        number = numbering(open_handover()).get(evidence.id)
        st.caption(f'출처: {where(evidence)}' + (f' · 근거 {number}' if number else ''))


def render_work_guide():
    picker, _ = st.columns([1, 3])
    with picker:
        reference = st.date_input('기준일', value=date.today(), key='guide_reference_date',
                                  help='연도 없는 날짜와 매월 일정에 이 날짜의 연도·월을 적용합니다.')
    guide = build_guide(st.session_state.evidences, st.session_state.get('scope_review'), today=reference)
    st.subheader('첫날·이번 주 업무 길잡이')
    st.write('가까운 일정 → 업무별 처리 내용 → 자료에 빠진 내용을 전임자에게 질문하는 순서로 보세요.')
    with st.expander('이 길잡이를 읽는 법'):
        st.markdown(
            f'- 기준일 {guide["as_of"]} · 포함한 근거 {guide["included_count"]}건에서 규칙으로 찾은 **검토 후보**입니다.\n'
            '- 연도 없는 날짜는 기준연도, 매월 일정은 기준월로 제안합니다. 추정 근거를 확인한 뒤 날짜를 확정하세요.\n'
            '- 업무 묶음과 항목은 원문 표현으로 나눈 제안이며, 실제 업무 순서는 담당자가 확인합니다.\n'
            '- 전임자 보충 설명은 문서 근거와 구분해 보관하고, 입력자 이름은 자기기입입니다.')
    if not guide['cards']:
        st.info('포함할 자료가 없습니다. 업무 범위·자료 선별에서 포함 여부를 먼저 확인해 주세요.')
        return
    demo = st.session_state.get('demo_session', False)
    if demo:
        notes = st.session_state.get('demo_guide_notes', {}).get(guide['context_key'], [])
    else:
        notes = list_guide_notes(guide['context_key'])
    answered = {note['question_id'] for note in notes}
    # Keep prior answers visible if a source is recategorized and the prompt disappears.
    remaining = [q for q in guide['questions'] if q['id'] not in answered]
    a, b, c = st.columns(3)
    a.metric('업무 묶음 제안', len(guide['cards']))
    b.metric('답변 미기록 질문', len(remaining))
    c.metric('보충 설명 기록', len(notes))
    soon = [item for item in guide['deadlines'] if item['status'] in ('오늘 날짜 후보', '7일 이내 날짜 후보')]
    past = [item for item in guide['deadlines'] if item['status'].startswith('기한 경과')]
    if soon:
        st.markdown('**오늘·7일 이내 확인할 일정**')
        for item in soon:
            st.write(f'{item["due"]} · {item["card"]} · {item["status"]}')
            st.caption(item['date_basis'])
            source_items([item['evidence']])
    else:
        st.info('현재 포함 자료에서 오늘·7일 이내의 일정 후보를 찾지 못했습니다. 일정이 없다는 의미는 아닙니다.')
    if past:
        with st.expander(f'날짜가 지난 자료 · 완료 여부 확인 {len(past)}건'):
            st.caption('날짜만으로 미완료·지연을 확정하지 않습니다. 전임자에게 처리 여부를 확인하세요.')
            for item in past:
                st.write(f'{item["due"]} · {item["card"]}')
                st.caption(item['date_basis'])
                source_items([item['evidence']])
    later = [item for item in guide['deadlines'] if item['status'] == '이후 날짜 후보']
    if later:
        with st.expander(f'7일 이후의 일정 후보 {len(later)}건'):
            for item in later:
                st.write(f'{item["due"]} · {item["card"]}')
                st.caption(item['date_basis'])
                source_items([item['evidence']])
    if guide['unresolved_dates']:
        with st.expander('유효한 날짜·회차 확인이 필요한 일정'):
            for item in guide['unresolved_dates']:
                st.warning(item['original'] + ' · ' + item['date_basis'])
                source_items([item['evidence']])
    st.markdown('### 업무별 실행 카드')
    st.caption('업무 묶음과 항목은 원문의 표현으로 나눈 제안입니다. 문장별 사실관계와 실제 업무 순서는 담당자가 확인하세요. 참고자료는 현재 할 일에 섞지 않습니다.')
    for card in guide['cards']:
        with st.expander(f'{card["title"]} · 원문 근거 {len(card["sources"])}건'):
            for field, items in card['fields'].items():
                st.markdown(f'**{field}**')
                if items:
                    source_items(items)
                else:
                    st.caption('현재 포함 자료에서 확인하지 못했습니다. 아래 전임자 질문에서 보충해 주세요.')
            if card['references']:
                st.markdown('**참고자료 · 현재 업무 여부 확인**')
                source_items(card['references'])
    st.markdown('### 전임자에게 물어볼 질문')
    st.caption('자료에 해당 표현이 없는 항목을 질문으로 제안합니다. 보충 설명은 문서 근거와 구분하고, 입력자 이름은 자기기입이며 신원 인증을 뜻하지 않습니다.')
    if guide['questions']:
        from work_guide import prioritized_questions
        top, rest = prioritized_questions(guide['questions'], answered)
        st.markdown('**먼저 물어볼 질문 ' + str(len(top)) + '개**')
        for number, q in enumerate(top, 1):
            st.markdown(f'{number}. [{q["card"]}] {q["question"]}' + (' · 답변 기록 있음' if q['id'] in answered else ''))
        st.caption('마감·담당자·미결 사항처럼 첫 주에 필요한 질문을 업무별로 골랐습니다.')
        show_all = st.toggle(f'질문 모두 보기 · {len(guide["questions"])}개', key='guide_show_all') if rest else False
        choices = top + (rest if show_all else [])
        question_id = st.selectbox('보충할 질문', [q['id'] for q in choices],
                                   format_func=lambda key: next(f'[{q["card"]}] {q["question"]}' + (' · 답변 기록 있음' if key in answered else '') for q in guide['questions'] if q['id'] == key),
                                   key='guide_question')
        question = next(q for q in guide['questions'] if q['id'] == question_id)
        st.info(question['reason'])
        from source_refs import label, numbering, open_handover
        by_id = {e.id: e for e in open_handover()}
        numbers = numbering(open_handover())
        st.caption('질문을 만든 업무 묶음의 근거: ' + ' / '.join(
            label(by_id[i], numbers) if i in by_id else i for i in question['source_ids']))
        previous = next((note for note in notes if note['question_id'] == question_id), None)
        revision = str(previous.get('id', len(notes))) if previous else 'new'
        key = guide['context_key'][:12] + question_id + revision
        with st.form('guide_answer_' + key):
            author = st.text_input('보충 설명 입력자 · 자기기입', value=previous['author'] if previous else '', max_chars=100)
            answer = st.text_area('전임자 보충 설명', value=previous['answer'] if previous else '', max_chars=12000,
                                  placeholder='문서에 없는 실제 처리 방법·주의사항을 작성해 주세요. 모르는 내용은 확인 필요로 남겨 주세요.')
            submitted = st.form_submit_button('전임자 보충 설명 저장')
        if submitted:
            try:
                if not author.strip() or not answer.strip():
                    raise ValueError('보충 설명과 입력자 이름을 입력해 주세요.')
                if demo:
                    note = dict(question_id=question_id, question=f'[{question["card"]}] {question["question"]}', answer=answer.strip(), author=author.strip(), updated_at='예시 체험 세션')
                    updated = [n for n in notes if n['question_id'] != question_id] + [note]
                    st.session_state.setdefault('demo_guide_notes', {})[guide['context_key']] = updated
                else:
                    save_guide_note(guide['context_key'], question_id, f'[{question["card"]}] {question["question"]}', answer, author)
                st.session_state['guide_note_saved'] = True
                st.rerun()
            except (ValueError, OSError, sqlite3.Error) as exc:
                st.error(str(exc))
        if st.session_state.pop('guide_note_saved', False):
            st.success('예시 체험 세션에 보충 설명을 보관했습니다.' if demo else '보충 설명을 이 PC에 저장했습니다. 수정 전 기록도 보존합니다.')
    else:
        st.info('현재 규칙으로 제안할 누락 질문이 없습니다. 인수인계 정보가 완전하다는 판정은 아닙니다.')
    if notes:
        with st.expander('전임자 보충 설명 · 문서 원문과 별도', expanded=True):
            for note in notes:
                st.write(note['question'])
                st.text(note['answer'])
                st.caption(f'전임자 보충 설명 · {note["author"]} (자기기입) · {note["updated_at"]}')
        if not demo:
            with st.expander('보충 설명 수정 이력'):
                for note in list_guide_notes(guide['context_key'], history=True):
                    st.text(f'{note["updated_at"]} · {note["author"]} · {note["question"]}\n{note["answer"]}')
    from source_refs import file_sources, open_handover
    from handover_brief import mask
    st.download_button('업무 길잡이·전임자 설명 다운로드', mask(file_sources(guide_markdown(guide, notes), open_handover())),
                       'workbaton_guide.md', key='guide_download')
    st.caption('보충 설명은 별도로 저장됩니다. 재실행 후 같은 자료로 이어가려면 인수인계서도 저장해 주세요. 자료의 포함 범위·원문이 달라지면 이전 설명을 자동 적용하지 않습니다.')
