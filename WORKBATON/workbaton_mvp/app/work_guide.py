"""Grounded work cards and interview prompts. All outputs are review candidates."""
from __future__ import annotations
from datetime import date, timedelta
import hashlib
import re
from handover_scope import selected_evidences, valid_review, BUCKETS
from date_candidates import parse_date_candidates

AREAS = ('교육', '구매', '계약', '예산', '회계', '월간 보고', '인사', '시설', '보안')
FIELDS = {
    '업무 목적': r'목적|위하여|위한|사업\s*개요|업무\s*개요',
    '담당·협의': r'담당|연락|협의|협조|책임|부서',
    '처리 절차': r'절차|순서|→|제출처|제출\s*방법|결재|승인',
    '일정': r'마감|기한|예정일|일정|매월|매년|까지',
    '미결·주의': r'미정|미완|미결|대기|아직|확인할|지연|주의|유의|협의\s*중',
}
QUESTIONS = {
    '업무 목적': '이 업무의 목적과 완료됐다고 판단하는 기준은 무엇인가요?',
    '담당·협의': '실무 담당자와 최종 확인자, 협의 부서는 누구인가요?',
    '처리 절차': '실제 처리 순서와 결재·제출 방법은 어떻게 되나요?',
    '일정': '다음 마감일과 반복 주기는 언제인가요?',
    '미결·주의': '현재 남아 있는 일과 후임자가 특히 주의해야 할 점은 무엇인가요?',
}
DATE = re.compile(r'(?<!\d)(20\d{2})\s*(?:[-./]|년)\s*(1[0-2]|0?[1-9])\s*(?:[-./]|월)\s*(3[01]|[12]\d|0?[1-9])(?:일)?(?!\d)')


HEADER_LABELS = {'업무', '담당', '담당자', '부서', '기한', '마감', '제출처', '구분', '내용', '비고', '일정', '예산', '이름'}


def header_only(text):
    parts = re.findall(r'(?:^|\|)\s*\d+열[^:]*:\s*([^|]*)', text)
    return bool(parts) and all(value.strip() in HEADER_LABELS for value in parts)


def field_present(field, text):
    if header_only(text) or not re.search(FIELDS[field], text):
        return False
    label = {'업무 목적': '목적', '담당·협의': '담당자?', '처리 절차': '절차', '일정': '일정|마감|기한', '미결·주의': '주의사항'}[field]
    if re.search(r'(?:' + label + r')\s*(?:[:：]|은|는)?\s*(?:미정|미확정|미기재|공란|없음|확인\s*필요)', text):
        return False
    return True


def context_key(evidences):
    # Include source content so corrections never inherit answers silently.
    value = '\n'.join(sorted(f'{e.id}\0{e.filename}\0{e.location}\0{e.text}' for e in evidences))
    return hashlib.sha256(value.encode()).hexdigest()


def all_areas():
    """Built-in work areas plus the organization's own words (기관 설정)."""
    try:
        from org_settings import areas
        return tuple(dict.fromkeys(AREAS + areas()))
    except Exception:          # settings are optional; never block the guide
        return AREAS


def build_guide(evidences, scope_review=None, today=None):
    work_areas = all_areas()
    evidences = list(evidences)
    evidence = selected_evidences(evidences, scope_review)
    today = today or date.today()
    reference_ids = {i['id'] for i in scope_review['items'] if i['bucket'] == BUCKETS[1]} if valid_review(evidences, scope_review) else set()
    scope = scope_review['scope'] if valid_review(evidences, scope_review) else ''
    groups = {}
    for e in evidence:
        if header_only(e.text):
            continue
        compact = re.sub(r'\s+', '', e.text)
        file_label = re.sub(r'\s+', '', e.filename)
        names = sorted((area for area in work_areas if re.sub(r'\s+', '', area) in compact),
                       key=lambda area: compact.index(re.sub(r'\s+', '', area)))
        file_names = [area for area in work_areas if re.sub(r'\s+', '', area) in file_label]
        if names and compact.index(re.sub(r'\s+', '', names[0])) <= 8:
            name = names[0]
        elif len(file_names) == 1:
            name = file_names[0]
        else:
            name = names[0] if names else scope or '업무 묶음 확인 필요'
        groups.setdefault(name, []).append(e)
    cards, deadlines, questions, unresolved_dates = [], [], [], []
    for name, sources in groups.items():
        card_id = hashlib.sha256(name.encode()).hexdigest()[:12]
        active = [e for e in sources if e.id not in reference_ids]
        fields = {field: [e for e in active if field_present(field, e.text)] for field in FIELDS}
        card = {'id': card_id, 'title': name, 'sources': sources, 'fields': fields,
                'references': [e for e in sources if e.id in reference_ids]}
        cards.append(card)
        for field, question in QUESTIONS.items():
            if not fields[field]:
                questions.append({'id': f'{card_id}:{field}', 'card': name, 'question': question, 'topic': field, 'weight': len(sources),
                                  'reason': f'현재 포함 자료에서 {field}을 확인할 수 있는 내용을 찾지 못했습니다. 실제 정보가 없다는 뜻은 아닙니다.',
                                  'source_ids': [e.id for e in sources]})
        # Even a procedure can omit the submission destination or actual form.
        for label, pattern, question in (
                ('제출처·양식', r'제출처|제출\s*대상|제출\s*양식|서식|양식|서식함', '제출처와 실제 사용할 최신 양식은 어디에 있나요?'),
                ('경험·주의사항', r'주의|유의|실수|반려|문제|지연', '이 업무에서 자주 생기는 실수와 예방 방법을 알려 주세요.')):
            if not any(re.search(pattern, e.text) for e in active):
                questions.append({'id': f'{card_id}:{label}', 'card': name, 'question': question, 'topic': label, 'weight': len(sources),
                                  'reason': f'현재 포함 자료에서 {label}을 확인하지 못했습니다. 전임자 설명으로 보충할 수 있습니다.',
                                  'source_ids': [e.id for e in sources]})
        seen = set()
        for e in active:
            for item in parse_date_candidates(e.text, reference_date=today):
                around = e.text[max(0, item['start']-25):item['end']+25]
                if not re.search(r'마감|기한|까지|제출일|예정일|일정|매월|매년', around):
                    continue
                if item['due_date'] is None:
                    unresolved_dates.append({'card':name, 'original':item['original'],
                                             'date_basis':item['basis'], 'evidence':e,
                                             'recurrence':item['recurrence'], 'day':item['day']})
                    continue
                due = date.fromisoformat(item['due_date'])
                identity = (e.id, due, item['recurrence'])
                if identity in seen:
                    continue
                seen.add(identity)
                status = '기한 경과 · 처리 여부 확인' if due < today else '오늘 날짜 후보' if due == today else '7일 이내 날짜 후보' if due <= today + timedelta(days=7) else '이후 날짜 후보'
                deadlines.append({'card': name, 'due': due.isoformat(), 'status': status, 'evidence': e,
                                  'date_basis':item['basis'], 'recurrence':item['recurrence'], 'day':item['day']})
    deadlines.sort(key=lambda item: (item['due'], item['card'], item['evidence'].id))
    return {'context_key': context_key(evidence), 'cards': cards, 'deadlines': deadlines,
            'questions': questions, 'unresolved_dates':unresolved_dates, 'included_count': len(evidence), 'as_of': today.isoformat()}


# What a successor needs first in the first week: deadlines, people, open issues, forms...
TOPIC_PRIORITY = ('일정', '담당·협의', '미결·주의', '제출처·양식', '처리 절차', '경험·주의사항', '업무 목적')


def prioritized_questions(questions, answered=(), limit=5):
    """Most useful questions first, spread across work cards; unanswered ones before answered."""
    rank = {topic: n for n, topic in enumerate(TOPIC_PRIORITY)}
    unsorted_card = '업무 묶음 확인 필요'
    ordered = sorted(questions, key=lambda q: (q['id'] in answered, q['card'] == unsorted_card,
                                                rank.get(q.get('topic'), 99), -q.get('weight', 0)))
    picked, cards, topics = [], set(), {}
    for q in ordered:                      # first pass: one per work card, a topic at most twice
        if len(picked) < limit and q['card'] not in cards and topics.get(q.get('topic'), 0) < 2:
            picked.append(q); cards.add(q['card']); topics[q.get('topic')] = topics.get(q.get('topic'), 0) + 1
    for q in ordered:                      # then fill by priority
        if len(picked) < limit and q not in picked:
            picked.append(q)
    rest = [q for q in ordered if q not in picked]
    return picked, rest


def guide_markdown(guide, notes=()):
    lines = ['# 업무 길잡이 · 담당자 검토용', '', f'기준일: {guide["as_of"]}',
             '등록 자료의 원문 발췌와 전임자 보충 설명을 구분합니다. 일정·업무 분류는 검토 후보입니다.', '']
    lines += ['## 일정 후보와 적용 기준', '']
    lines += [f'- {item["due"]} · {item["card"]} · {item["date_basis"]} [근거: {item["evidence"].id}]' for item in guide['deadlines']]
    lines += [f'- 날짜 확인 필요 · {item["original"]} · {item["date_basis"]} [근거: {item["evidence"].id}]' for item in guide.get('unresolved_dates', [])]
    lines.append('')
    for card in guide['cards']:
        lines += [f'## {card["title"]}', '']
        for field, items in card['fields'].items():
            lines += [f'### {field}', '']
            lines += [f'- {e.text} [근거: {e.id} · {e.filename} · {e.location}]' for e in items] or ['- 현재 포함 자료에서 확인하지 못함 · 전임자 확인 필요']
            lines.append('')
        if card['references']:
            lines += ['### 참고자료', ''] + [f'- {e.text} [근거: {e.id}]' for e in card['references']] + ['']
    lines += ['## 전임자에게 확인할 질문', '']
    for question in guide['questions']:
        lines += [f'- [{question["card"]}] {question["question"]}', f'  - 확인 이유: {question["reason"]}']
    if notes:
        lines += ['', '## 전임자 보충 설명 · 문서 원문과 별도', '']
        for note in notes:
            lines += [f'### {note["question"]}', f'입력자(자기기입): {note["author"]} · 저장: {note["updated_at"]}',
                      note['answer'], '']
    return '\n'.join(lines)
