"""Conservative, local scope suggestions. No source removal or model calls."""
from __future__ import annotations
import re
from engine import draft

BUCKETS = ('핵심 인수자료', '참고자료', '제외 후보', '확인 필요')
ACTION = ('마감', '기한', '예정', '미결', '미완료', '진행 중', '진행중', '협의 중', '협의중',
          '대기', '해야', '필요', '절차', '담당', '매월', '매년', '제출', '결재', '요청', '연락', '협조', '지연', '미정', '준비', '일정')
HISTORY = ('완료된', '종료된', '처리 완료', '처리완료', '구버전', '이전 버전', '과거 사례', '참고용')
DATES = re.compile(r'\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{4}년\s*\d{1,2}월\s*\d{1,2}일')


def terms(value):
    return list(dict.fromkeys(t.strip().casefold() for t in re.split(r'[,，;\n]+', value) if len(t.strip()) >= 2))


def valid_review(evidences, state):
    if not isinstance(state, dict) or state.get('version') != 1:
        return False
    ids = [e.id for e in evidences]
    items = state.get('items', [])
    return (isinstance(items, list) and state.get('evidence_ids') == ids
            and len(items) == len(ids) and {i.get('id') for i in items if isinstance(i, dict)} == set(ids)
            and all(isinstance(i, dict) and i.get('bucket') in BUCKETS
                    and type(i.get('include')) is bool and isinstance(i.get('reason'), str) for i in items))


def suggest_scope(evidences, scope, keywords='', exclusions=''):
    evidences = list(evidences)
    positive = terms(keywords) or [t for t in re.findall(r'[가-힣A-Za-z0-9]{2,}', scope.casefold())
                                   if t not in ('업무', '인수인계', '자료', '관련')]
    negative = terms(exclusions)
    if not scope.strip() or not positive:
        raise ValueError('인수받을 업무와 구체적인 핵심어를 입력해 주세요. 핵심어는 쉼표로 구분하며 두 글자 이상이어야 합니다.')
    items = []
    for e in evidences:
        body, name = e.text.casefold(), e.filename.casefold()
        matched = [t for t in positive if t in body]
        filename_match = [t for t in positive if t in name]
        excluded = [t for t in negative if t in body or t in name]
        if excluded and (matched or filename_match):
            bucket, reason = BUCKETS[3], '업무 핵심어와 제외어가 함께 나타나 담당자 확인이 필요합니다.'
        elif excluded:
            bucket, reason = BUCKETS[2], '입력한 제외어와 일치: ' + ', '.join(excluded)
        elif matched:
            historical = any(t in body or t in name for t in HISTORY)
            actionable = any(t in body for t in ACTION) or bool(DATES.search(e.text))
            if historical and actionable:
                bucket, reason = BUCKETS[3], '업무 관련 내용에 완료·구버전 표현과 후속 업무 표현이 함께 있습니다.'
            elif historical or not actionable:
                bucket, reason = BUCKETS[1], '업무 핵심어 일치: ' + ', '.join(matched) + ' · 배경·참고 내용 후보'
            else:
                bucket, reason = BUCKETS[0], '업무 핵심어 일치: ' + ', '.join(matched) + ' · 일정·담당·후속 업무 표현 포함'
        else:
            bucket = BUCKETS[3]
            reason = ('파일명만 업무 핵심어와 일치합니다. 본문의 관련성을 확인하세요.' if filename_match
                      else '업무 핵심어 일치가 없습니다. 무관하다고 단정하지 않고 확인 대상으로 남겼습니다.')
        items.append({'id': e.id, 'bucket': bucket, 'reason': reason, 'include': bucket in BUCKETS[:2]})

    # Only flag near-identical statements whose explicit dates differ. This is a
    # request to compare sources, not a claim to detect all semantic conflicts.
    dated = {}
    for e, item in zip(evidences, items):
        dates = tuple(DATES.findall(e.text))
        if dates and item['bucket'] != BUCKETS[2]:
            skeleton = re.sub(r'\s+', '', DATES.sub('<DATE>', e.text)).casefold()
            dated.setdefault(skeleton, []).append((dates, item))
    for group in dated.values():
        if len({dates for dates, _ in group}) > 1:
            for _, item in group:
                item.update(bucket=BUCKETS[3], reason='비슷한 문장의 날짜가 다른 자료가 있습니다. 원문을 비교해 주세요.', include=False)

    # Choose a useful representative before flagging exact duplicate passages.
    rank = {b: i for i, b in enumerate((BUCKETS[0], BUCKETS[1], BUCKETS[3], BUCKETS[2]))}
    seen = {}
    for e, item in sorted(zip(evidences, items), key=lambda pair: rank[pair[1]['bucket']]):
        signature = re.sub(r'\s+', '', e.text).casefold()
        if signature in seen:
            source = seen[signature]
            item.update(bucket=BUCKETS[2], include=False,
                        reason=f'동일 본문 중복 후보 · 대표 근거 {source.id} ({source.filename}, {source.location})')
        else:
            seen[signature] = e
    return {'version': 1, 'scope': scope.strip(), 'keywords': keywords, 'exclusions': exclusions,
            'evidence_ids': [e.id for e in evidences], 'items': items}


def selected_evidences(evidences, state=None):
    evidences = list(evidences)
    if not valid_review(evidences, state):
        return evidences
    included = {item['id'] for item in state['items'] if item['include']}
    return [e for e in evidences if e.id in included]


def scoped_draft(evidences, state=None):
    evidences = list(evidences)
    selected = selected_evidences(evidences, state)
    if not valid_review(evidences, state):
        return draft(selected)
    if not selected:
        raise ValueError('초안에 포함할 자료가 없습니다. 분류표의 포함 항목을 확인해 주세요.')
    reference_ids = {i['id'] for i in state['items'] if i['bucket'] == BUCKETS[1]}
    main = [e for e in selected if e.id not in reference_ids]
    reference = [e for e in selected if e.id in reference_ids]
    text = draft(main)
    text += f'\n\n## 업무 범위와 자료 선별\n\n- 인수 업무: {state["scope"]}\n- 전체 근거 {len(evidences)}건 중 담당자 선택 {len(selected)}건\n- 핵심어·표현 기반 선별 제안입니다. 관련성과 최신성은 원문으로 확인하세요.\n'
    if reference:
        text += '\n## 참고자료\n\n' + '\n'.join(
            f'- {e.text[:350]}  **[근거: {e.id}]**' for e in reference)
    return text
