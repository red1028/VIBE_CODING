"""Shared screen helper: show the built-in AI answer while it is being written."""
import streamlit as st
from ai_provider import AIError
from local_ai import AnswerStream, NO_MATCH


def render_hits(hits, numbered, title='답변에 쓴 근거'):
    """Each source the answer used: label in the header; open it for the full text, the sentences
    right before and after it in the same file, and where the file came from."""
    from source_refs import label, neighbors, numbering, short_location
    if not hits:
        return
    numbers = numbering(numbered)
    st.markdown(f'**{title}** · 눌러서 원문 전체와 앞뒤 내용을 볼 수 있어요')
    for evidence in hits:
        preview = evidence.text[:50] + ('…' if len(evidence.text) > 50 else '')
        with st.expander(f'{label(evidence, numbers)} — {preview}'):
            before, after, total = neighbors(evidence, numbered)
            for item in before:
                st.caption(f'↑ 바로 앞 · 근거 {numbers.get(item.id, "?")} · {short_location(item.location)}')
                st.caption(item.text)
            st.markdown('**원문 전체**')
            with st.container(border=True):
                st.write(evidence.text)
            for item in after:
                st.caption(f'↓ 바로 뒤 · 근거 {numbers.get(item.id, "?")} · {short_location(item.location)}')
                st.caption(item.text)
            st.caption(f'파일: {evidence.filename} · 위치: {evidence.location} · 분류: {evidence.category}'
                       + (f' · 이 파일의 근거 {total}건' if total > 1 else ''))


def stream_local_answer(query, evidences, config=None, detail='brief', numbered=None):
    """Render the draft as it is generated and return (validated text, hits).

    The draft keeps short [R#] tags; the final text replaces it after citation checks.
    On AIError the draft is removed before re-raising, so an unverified answer never
    stays on screen. The returned text keeps evidence IDs; the screen shows '[근거 N]',
    numbered over `numbered` (the whole open handover) so every screen uses the same numbers."""
    from source_refs import readable_ids
    stream = AnswerStream(query, evidences, config, detail)
    box = st.empty()
    if stream.request is None:
        box.text(NO_MATCH)
        return NO_MATCH, []
    box.caption('이 PC의 내장 AI가 관련 근거를 읽고 있습니다. 첫 글자가 나오면 이어서 표시합니다…')
    draft = ''
    try:
        for piece in stream:
            draft += piece
            box.text(draft + ' ▌')
    except AIError:
        box.empty()
        raise
    box.text(readable_ids(stream.text, numbered or evidences))
    return stream.text, stream.hits
