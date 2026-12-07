"""One-page handover brief screen: monthly to-dos, people to consult, open issues."""
from datetime import date
from pathlib import Path
from html import escape
import streamlit as st
from handover_brief import annual_calendar, build_brief, brief_markdown, calendar_cards, month_items

LIMIT = 15


def _source(evidence, kind=None):
    label = f'[{kind}{" · 공식 확인 필요" if kind in ("개인 메모", "메일") else ""}] ' if kind else ''
    from source_refs import numbering, open_handover, where
    number = numbering(open_handover()).get(evidence.id)
    return f'{label}출처: {where(evidence)}' + (f' · 근거 {number}' if number else '')


def _entry(title, body, meta):
    st.markdown(f'<div class="wb-brief-entry"><strong>{escape(title)}</strong>'
                + (f'<div>{escape(body)}</div>' if body else '')
                + f'<span class="wb-brief-meta">{escape(meta)}</span></div>', unsafe_allow_html=True)


def render_handover_brief():
    picker, _ = st.columns([1, 3])
    with picker:
        reference = st.date_input('기준일', value=date.today(), key='brief_reference_date',
                                  help='연도 없는 날짜(예: 3월 15일, 11. 11.)와 매월 일정에 이 날짜의 연도·월을 적용합니다.')
    brief = build_brief(st.session_state.evidences, st.session_state.get('scope_review'), today=reference,
                        report=st.session_state.get('report'))
    st.subheader('인수인계 한 장 요약')
    if not brief['included_count']:
        st.info('요약할 자료가 없습니다. 자료를 가져오거나 업무 범위·자료 선별의 포함 여부를 확인해 주세요.')
        return
    with st.expander('이 요약을 읽는 법'):
        st.markdown(
            f'- 포함 근거 {brief["included_count"]}/{brief["total_count"]}건에서 찾은 **검토 후보**입니다. 틀린 내용은 ‘내용 확인·수정’에서 고쳐 주세요.\n'
            '- 모든 항목 아래의 출처(파일 · 위치 · 근거 번호)로 원문 위치를 확인할 수 있습니다.\n'
            '- 연도 없는 날짜는 기준일의 연도로, ‘매월’ 일정은 매달 표시합니다. 실제 날짜는 원문으로 확인하세요.\n'
            '- 사람·부서는 원문에 나온 표현이며 현재 소속·연락처의 최신성은 확인이 필요합니다.\n'
            '- 항목을 찾지 못했다고 해서 해당 업무·현안이 없다는 뜻은 아닙니다.')
    if brief['personal_info']:
        kinds = ', '.join(f'{kind} {len(ids)}건' for kind, ids in brief['personal_info'].items())
        st.warning(f'개인정보로 보이는 내용이 있습니다: {kinds}. 이 요약에서는 가려서 표시합니다. '
                   '인수인계서·패키지를 전달하기 전에 원문 발췌에 남아 있는지 확인해 주세요.')

    from collections import Counter
    kinds = Counter(kind for kind, _ in brief['source_kinds'].values())
    st.caption('자료 구분: ' + ' · '.join(f'{k} {kinds[k]}개' for k in ('공식 문서', '개인 메모', '메일', '기타 자료') if kinds[k])
               + ' — 개인 메모·메일에서 나온 항목은 ‘공식 확인 필요’로 표시합니다.')
    month = reference.month
    a, b, c = st.columns(3)
    a.metric(f'{month}월 할 일', len(month_items(brief, month)))
    b.metric('협의할 사람·부서', len(brief['contacts']))
    c.metric('진행 중인 현안', len(brief['issues']))

    _year_calendar(brief, month)

    todo, people, issues = st.columns(3, gap='medium')
    with todo:
        with st.container(border=True):
            st.markdown('#### 월별 할 일')
            st.session_state.setdefault('brief_month', month)
            picked = st.selectbox('월 선택', list(range(1, 13)),
                                  format_func=lambda m: f'{brief["year"]}년 {m}월 · {len(month_items(brief, m))}건',
                                  key='brief_month', label_visibility='collapsed')
            items = month_items(brief, picked)
            if not items:
                st.caption('이 달의 날짜가 있는 할 일을 자료에서 찾지 못했습니다.')
            for item in items:
                tag = ' · 매월' if item['recurrence'] == 'monthly' else ' · 매년(추정)' if item['recurrence'] == 'yearly' else ''
                meta = _source(item['evidence'], item.get('kind')) + (' · 날짜 추정, 원문 확인' if '확인 필요' in item['basis'] else '')
                if item.get('corrected_from') or item.get('conflict'):
                    meta = item['basis'] + ' · ' + _source(item['evidence'], item.get('kind'))
                _entry(f'{picked}월 {item["day"]}일 · {item["card"]}{tag}', item['snippet'], meta)
            if brief['other_years']:
                with st.expander(f'{brief["year"]}년 외 일정 {len(brief["other_years"])}건'):
                    for item in brief['other_years']:
                        _entry(f'{item["due"]} · {item["card"]}', item['snippet'], _source(item['evidence']))
            if brief['unresolved_dates']:
                st.caption(f'날짜 확인 필요 {len(brief["unresolved_dates"])}건 → ‘업무 길잡이’ 탭')
    with people:
        with st.container(border=True):
            st.markdown('#### 협의할 사람·부서')
            if not brief['contacts']:
                st.caption('자료에서 부서·직위 표현을 찾지 못했습니다. 전임자에게 협의 대상을 확인해 주세요.')
            for contact in brief['contacts'][:LIMIT]:
                roles = ' · '.join(contact['roles']) or '역할 확인 필요'
                first = contact['mentions'][0]['evidence']
                more = f' 외 {len(contact["mentions"]) - 1}건' if len(contact['mentions']) > 1 else ''
                from source_refs import where
                meta = f'출처: {where(first)}{more}' + (' · 연락처 기재(가림)' if contact.get('has_contact') else '')
                _entry(f'{contact["name"]} · {roles}', '', f'{contact["kind"]} · {meta}')
            if brief['contacts']:
                with st.expander('언급된 원문 보기'):
                    for contact in brief['contacts'][:LIMIT]:
                        for mention in contact['mentions']:
                            _entry(contact['name'], mention['snippet'], _source(mention['evidence']))
            if len(brief['contacts']) > LIMIT:
                st.caption(f'외 {len(brief["contacts"]) - LIMIT}곳은 요약 파일에 포함됩니다.')
    with issues:
        with st.container(border=True):
            st.markdown('#### 진행 중인 현안')
            if not brief['issues']:
                st.caption('‘진행 중·협의 중·미정’ 같은 표현이 있는 자료를 찾지 못했습니다.')
            for issue in brief['issues'][:LIMIT]:
                title = issue['signal'] + (' · 완료 표현도 있음' if issue['mixed'] else '')
                _entry(title, issue['snippet'], _source(issue['evidence'], issue.get('kind')))
            if len(brief['issues']) > LIMIT:
                st.caption(f'외 {len(brief["issues"]) - LIMIT}건은 요약 파일에 포함됩니다.')
            if brief.get('lessons'):
                with st.expander(f'과거 경험·교훈 {len(brief["lessons"])}건 · 현재 현안 아님'):
                    st.caption('‘작년·예전·~한 적이 있다’처럼 지난 일을 말하는 문장입니다. 같은 실수를 막는 데 참고하세요.')
                    for item in brief['lessons']:
                        _entry(item['signal'], item['snippet'], _source(item['evidence'], item.get('kind')))
    if brief['questions']:
        st.info(f'자료에서 확인하지 못한 내용으로 전임자 질문 {brief["questions"]}개를 제안했습니다. ‘업무 길잡이’ 탭에서 보충 설명을 받아 두세요.')
    from source_refs import open_handover
    st.download_button('한 장 요약 다운로드 (Markdown)', summary_download(brief, open_handover()), 'workbaton_brief.md', key='brief_download')


def _pick_month(month):
    st.session_state['brief_month'] = month


def _year_calendar(brief, current):
    """Twelve month cards (4 x 3): darker = more dated deadlines, outlined = this month.
    Each card's button opens that month in '월별 할 일' below, with sources."""
    with st.container(border=True, key='year_calendar'):
        st.markdown(f'#### 연간 업무 달력 · {brief["year"]}년')
        st.caption('색이 진할수록 마감·일정이 많은 달입니다. 테두리는 이번 달. ‘이 달 보기’를 누르면 아래 월별 할 일에서 근거와 함께 볼 수 있습니다.')
        cards = calendar_cards(brief, current)
        for row in range(3):
            cols = st.columns(4, gap='small')
            for col, card in zip(cols, cards[row * 4:row * 4 + 4]):
                with col:
                    lines = ''.join(f'<li><b>{day}일</b> {escape(name[:18])}</li>' for day, name in card['top'])
                    if card['more']:
                        lines += f'<li class="more">외 {card["more"]}건</li>'
                    if not card['top']:
                        lines += '<li class="none">날짜 있는 일정 없음</li>'
                    repeats = f'<div class="rep">매월 반복 {card["repeats"]}건</div>' if card['repeats'] else ''
                    st.markdown(f'<div class="wb-cal-card lv{card["level"]}{" now" if card["current"] else ""}">'
                                f'<div class="head"><span class="m">{card["month"]}월</span>'
                                f'<span class="n">{card["dated"]}건</span></div><ul>{lines}</ul>{repeats}</div>',
                                unsafe_allow_html=True)
                    st.button('이 달 보기', key=f'cal_{card["month"]}', on_click=_pick_month, args=(card['month'],),
                              width='stretch', type='tertiary')
        with st.expander('표로 보기'):
            st.dataframe(annual_calendar(brief), hide_index=True, width='stretch', height=36 * 13 + 4)


def summary_download(brief, evidences):
    """The downloaded summary: sources as '(출처: 파일 · 위치)', then masked once more as a whole, so
    nothing added after the per-item masking (file names, locations) carries personal information."""
    from handover_brief import mask
    from source_refs import file_sources
    return mask(file_sources(brief_markdown(brief), evidences))
