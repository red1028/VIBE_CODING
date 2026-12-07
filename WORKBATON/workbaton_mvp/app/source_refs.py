"""People read '근거 3 · 파일 · 위치', not 'E-3cc7e8f62f6b'.

Evidence IDs stay the stored, stable key (provenance, review corrections, packages). This module
only changes what is *shown*: every screen numbers the evidence of the open handover the same way
(근거 1, 2, 3 … in the order of the current evidence list), and the editor converts back exactly
before saving or comparing, so an untouched draft never looks 'changed'.
"""
from __future__ import annotations
import re

ID = r'E-[A-Za-z0-9_-]+'
STORED_TAG = re.compile(r'\[근거: (' + ID + r')\]')          # exactly what drafts write
SHOWN_TAG = re.compile(r'\[근거 (\d{1,6})\]')
BRACKET_ID = re.compile(r'\[(' + ID + r')\]')                 # AI answers: [E-…]
LABELLED_ID = re.compile(r'근거:?\s*(' + ID + r')')            # '근거 E-…', '근거: E-…'
BARE_ID = re.compile(r'\b(' + ID + r')\b')


def numbering(evidences):
    """{evidence id: number}, 1-based, in list order."""
    return {e.id: n for n, e in enumerate(evidences, 1)}


def open_handover():
    """Evidence of the handover open on screen (the list every '근거 N' refers to)."""
    import streamlit as st
    return st.session_state.get('evidences') or []


def short_location(location):
    location = re.sub(r'^kordoc [\d.]+ · ', '', location or '')
    return location.replace('기본 추출(대체 처리) · ', '')


def file_name(evidence):
    return evidence.filename.replace('\\', '/').rsplit('/', 1)[-1]


def where(evidence):
    """'체험용_교육준비.txt · 3행' — personal information in a file name or location is masked too
    (a phone number in a file name must not survive where the text itself is masked)."""
    from handover_brief import mask
    return mask(f'{file_name(evidence)} · {short_location(evidence.location)}')


def label(evidence, numbers):
    n = numbers.get(evidence.id)
    return (f'근거 {n} · ' if n else '') + where(evidence)


def to_display(text, evidences):
    """Draft text for the editor: '[근거: E-3cc7…]' -> '[근거 3]'. Unknown IDs stay as they are."""
    numbers = numbering(evidences)
    return STORED_TAG.sub(lambda m: f'[근거 {numbers[m.group(1)]}]' if m.group(1) in numbers else m.group(0), text or '')


def to_storage(text, evidences):
    """Inverse of to_display: '[근거 3]' -> '[근거: E-3cc7…]'. Numbers that point nowhere stay as typed."""
    ids = {n: e.id for n, e in enumerate(evidences, 1)}
    return SHOWN_TAG.sub(lambda m: f'[근거: {ids[int(m.group(1))]}]' if int(m.group(1)) in ids else m.group(0), text or '')


def readable_ids(text, evidences):
    """Any text with IDs (AI answers, search results): every known ID becomes '근거 N'."""
    numbers = numbering(evidences)
    def num(ident, fallback):
        return f'근거 {numbers[ident]}' if ident in numbers else fallback
    text = BRACKET_ID.sub(lambda m: f'[{num(m.group(1), m.group(1))}]', text or '')
    text = LABELLED_ID.sub(lambda m: num(m.group(1), m.group(0)), text)
    return BARE_ID.sub(lambda m: num(m.group(1), m.group(0)), text)


def neighbors(evidence, evidences, span=1):
    """(before, after, total): evidence from the same file right around this one, in reading order
    (extraction order), so a reader sees the sentence in its surrounding context."""
    same = [e for e in evidences if e.filename == evidence.filename]
    try:
        at = next(i for i, e in enumerate(same) if e.id == evidence.id)
    except StopIteration:
        return [], [], len(same)
    return same[max(0, at - span):at], same[at + 1:at + 1 + span], len(same)


def used_numbers(text, evidences):
    """(number, evidence) for the '[근거 N]' tags in shown text, in order of first use."""
    by_number = dict(enumerate(evidences, 1))
    seen = dict.fromkeys(int(n) for n in SHOWN_TAG.findall(text or ''))
    return [(n, by_number[n]) for n in seen if n in by_number]


def file_sources(text, evidences):
    """Downloaded Markdown is read outside the app: '[근거: E-…]' -> '(출처: 파일 · 위치)'."""
    by_id = {e.id: e for e in evidences}
    def many(match):
        found = [by_id[i] for i in re.findall(ID, match.group(1)) if i in by_id]
        return f'(출처: {"; ".join(where(e) for e in found)})' if found else match.group(0)
    return re.sub(r'\*{0,2}\[근거:\s*([^\]]+)\]\*{0,2}', many, text or '')
