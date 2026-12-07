"""One-page handover brief: monthly to-dos, people to consult, open issues.

Every entry is a review candidate linked to an evidence ID. Nothing here creates
facts that are absent from the source text: dates come from the shared date
parser (with stated assumptions), people/organizations are surface matches and
issues are sentences containing explicit open-state expressions.
"""
from __future__ import annotations
from calendar import monthrange
from datetime import date
import re

from handover_scope import BUCKETS, selected_evidences, valid_review
from work_guide import build_guide, header_only

TITLES = ('주무관', '사무관', '서기관', '부이사관', '이사관', '과장', '팀장', '국장', '실장', '계장',
          '주사보', '주사', '연구관', '연구사', '부장', '차장', '본부장', '센터장', '단장', '대리', '담당관')
PERSON = re.compile(r'(?<![가-힣])([가-힣]{0,4}?)\s?(' + '|'.join(sorted(TITLES, key=len, reverse=True)) + r')(?=$|[^가-힣]|(?:과|와|이|가|은|는|을|를|에게|에|의|께서|께|님|도|로|으로|만)(?![가-힣]))')
# Organization units. Suffix-only matching is noisy in Korean, so require a
# prefix of two or more characters starting with a letter, and drop common
# non-organization words.
ORG = re.compile(r'(?<![가-힣A-Za-z0-9])([가-힣A-Za-z][가-힣A-Za-z0-9]{1,11}?(?:담당관실|사업단|지원단|위원회|센터|본부|팀|과|실|국|처|청|부))'
                 r'(?=$|[\s,·/()\[\]:]|와|과|에|의|은|는|이|가|을|를|로|으로|에서|과의|와의|장)')
# '과' is also the conjunction "and" (예: 명단 확정과 강의자료). Accept it as a
# department only when a particle or a role word follows directly.
GWA_FOLLOW = re.compile(r'(?:에|의|와|로|장|에서|은|는|이|가|을|를|$|[,·/()\[\]:])|\s*(?:담당|협의|협조|제출|요청|문의|확인|소관|주관|직원|주무관|사무관|서기관|과장|팀장)')
PARTICLE_END = ('은', '는', '이', '가', '을', '를', '에', '의', '와', '과', '도', '로', '서', '고', '며', '면', '및')
# Words that are never organizations even as the end of a longer word.
NOT_ORG_SUFFIX = ('결과', '효과', '사실', '확실', '현실', '부실', '손실', '분실', '충실', '진실', '절실', '교실',
                  '회의실', '사무실', '실험실', '강의실', '자료실', '대기실', '화장실',
                  '결국', '전국', '당국', '한국', '외국', '시국', '정국', '난국', '본국', '각국', '타국',
                  '근처', '대처', '출처', '연락처', '거래처', '조처', '용처', '문의처', '접수처', '신청처',
                  '여부', '첨부', '납부', '내부', '외부', '세부', '기부', '장부', '배부', '간부', '대부')
# Exact words only: as suffixes they end real units (인사과, 환경과, 교통과, 감사과).
NOT_ORG_EXACT = {'전부', '교부', '정부', '범정부', '지방정부', '중앙정부', '전자정부', '각부', '성과', '경과', '초과', '통과', '부과', '사과', '교과', '방과', '전과', '이과', '문과',
                 '가상팀', '해당팀', '각팀', '모든팀', '우리팀', '참가팀', '참여팀', '우수팀', '수상팀', '본선팀',
                 '결선팀', '신청팀', '상대팀', '전체팀', '해당과', '각과', '관련과', '해당실', '각실'}
ROLES = (('협의', r'협의|협조|조율|논의'), ('제출·보고', r'제출|보고|송부|통보'),
         ('담당', r'담당|책임|주관|소관'), ('검토·결재', r'검토|결재|승인|확인'), ('연락·문의', r'연락|문의|안내'))
OPEN = re.compile(r'진행\s*중|협의\s*중|검토\s*중|조율\s*중|미정|미확정|미완료?|미결|대기|보류|지연|아직|확인할|확인\s*필요|남아\s*있')
CLOSED = re.compile(r'완료되었|완료했|완료함|처리\s*완료|종료되었|해결되었')

PII = {
    '주민등록번호': re.compile(r'(?<!\d)\d{6}\s?-\s?[1-4]\d{6}(?!\d)'),
    '휴대전화번호': re.compile(r'(?<!\d)01[016789]\s?-?\s?\d{3,4}\s?-?\s?\d{4}(?!\d)'),
    '전자우편': re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),
}
PHONE = re.compile(r'(?<!\d)0\d{1,2}\s?[-)]\s?\d{3,4}\s?-\s?\d{4}(?!\d)')


def mask(text):
    """Mask personal identifiers for on-screen and exported summaries."""
    text = PII['주민등록번호'].sub(lambda m: m.group()[:6] + '-*******', text)
    text = PII['휴대전화번호'].sub(lambda m: re.sub(r'\d(?=\d{0,3}$)', '*', m.group()), text)
    text = PHONE.sub(lambda m: re.sub(r'\d(?=\d{0,3}$)', '*', m.group()), text)
    return PII['전자우편'].sub(lambda m: m.group()[0] + '***@' + m.group().split('@', 1)[1], text)


def personal_info_findings(evidences):
    """Counts of personal identifiers per kind. Detection only; sources are untouched."""
    findings = {}
    for e in evidences:
        for kind, pattern in PII.items():
            if pattern.search(e.text):
                findings.setdefault(kind, []).append(e.id)
    return findings


def tidy(text):
    """Readable one-liner: drop empty spreadsheet cells ('| | |') and memo bullet markers."""
    text = re.sub(r'\|(\s*\|)+', '|', text)
    text = re.sub(r'^\s*[-·•]\s+', '', text.strip())
    return re.sub(r'\s*\|\s*', ' | ', text).strip(' |')


def _snippet(text, start, end, width=70):
    left, right = max(0, start - width), min(len(text), end + width)
    return ('…' if left else '') + tidy(text[left:right]) + ('…' if right < len(text) else '')


def _roles(text):
    return [label for label, pattern in ROLES if re.search(pattern, text)]


def extract_contacts(evidences):
    """People and organization units mentioned in the sources, grouped by name."""
    found = {}

    def add(name, kind, e, match):
        entry = found.setdefault(name, {'name': name, 'kind': kind, 'roles': [], 'mentions': []})
        around = e.text[max(0, match.start() - 40):match.end() + 40]
        for role in _roles(around):
            if role not in entry['roles']:
                entry['roles'].append(role)
        if all(m['evidence'].id != e.id for m in entry['mentions']):
            entry['mentions'].append({'evidence': e, 'snippet': mask(_snippet(e.text, match.start(), match.end()))})
        entry['has_contact'] = entry.get('has_contact', False) or bool(PHONE.search(around) or PII['휴대전화번호'].search(around) or PII['전자우편'].search(around))

    for e in evidences:
        if header_only(e.text):
            continue
        people = []
        for match in PERSON.finditer(e.text):
            surname, title = match.groups()
            spaced = match.group()[len(surname):len(surname) + 1].isspace()
            # "결과는 국장" is a title after a particle, not a person named 결과는.
            if (not surname or surname in ('가상', '담당', '해당', '각', '전임', '후임', '신임', '현', '전', '부서')
                    or surname.endswith(PARTICLE_END) or (spaced and len(surname) < 2)):
                name = title
            else:
                name = surname + ' ' + title
            people.append(match.span())
            add(name, '사람', e, match)
        for match in ORG.finditer(e.text):
            name = match.group(1)
            if name in NOT_ORG_EXACT or name.endswith(NOT_ORG_SUFFIX):
                continue
            if any(a <= match.start() < b for a, b in people):
                continue
            if (name.endswith('과') and not GWA_FOLLOW.match(e.text, match.end())
                    and not PERSON.match(e.text, match.end() + 1)):
                continue
            add(name, '부서·기관', e, match)
    order = {'협의': 0, '제출·보고': 1, '담당': 2, '검토·결재': 3, '연락·문의': 4}
    contacts = list(found.values())
    for c in contacts:
        c['roles'].sort(key=order.get)
    contacts.sort(key=lambda c: (-len(c['mentions']), not c['roles'], c['kind'] != '부서·기관', c['name']))
    return contacts


PAST = re.compile(r'작년|지난해|전년도?|예전|과거|이전에|당시|적이\s*있|했었|였었|던\s*적|지난\s*(?:번|달|분기)')
PRESENT = re.compile(r'현재|아직|지금|진행\s*중|대기\s*중|협의\s*중|검토\s*중|조율\s*중|올해|금년|이번|남아\s*있')
NEGATED = re.compile(r'\s*(?:은|는|이|가)?\s*(?:없|아님|아닙|않|해소|해결)')
SENTENCE = re.compile(r'[^.!?。\n]+[.!?。]?')


def _issue_state(sentence, match):
    """'current' open issue, 'lesson' (past experience, not a current issue) or None (negated)."""
    if NEGATED.match(sentence, match.end()):
        return None                                   # '지연 없음', '미정 사항은 없습니다'
    past, present = PAST.search(sentence), PRESENT.search(sentence)
    if past and not present:
        return 'lesson'
    return 'current'


def extract_issues(evidences, with_lessons=False):
    """Open issues stated in the present; past experiences go to lessons (not current issues)."""
    issues, lessons = [], []
    for e in evidences:
        if header_only(e.text):
            continue
        found = None
        for sentence in SENTENCE.finditer(e.text):
            for match in OPEN.finditer(sentence.group()):
                state = _issue_state(sentence.group(), match)
                if state is None:
                    continue
                start, end = sentence.start() + match.start(), sentence.start() + match.end()
                found = (state, match, start, end, bool(PAST.search(sentence.group()) and PRESENT.search(sentence.group())))
                break
            if found and found[0] == 'current':
                break
        if not found:
            continue
        state, match, start, end, mixed_time = found
        item = {'evidence': e, 'signal': re.sub(r'\s+', ' ', match.group()),
                'snippet': mask(_snippet(e.text, start, end, 110)),
                'mixed': bool(CLOSED.search(e.text)) or mixed_time}
        (issues if state == 'current' else lessons).append(item)
    return (issues, lessons) if with_lessons else issues


CITATION = re.compile(r'\[(?:근거:\s*)?(E-[A-Za-z0-9_-]+)\]')


def reviewed_dates(report, today):
    """Dates the predecessor wrote on each cited line of the reviewed draft, by evidence ID:
    {'dates': one-off dates (ISO), 'monthly': days of '매월 N일'}."""
    from date_candidates import parse_date_candidates
    found = {}
    for line in (report or '').splitlines():
        ids = CITATION.findall(line)
        if not ids:
            continue
        text = CITATION.sub('', line)
        candidates = parse_date_candidates(text, reference_date=today)
        dates = {c['due_date'] for c in candidates if c['due_date'] and c['recurrence'] != 'monthly'}
        days = {c['day'] for c in candidates if c['recurrence'] == 'monthly'}
        for evidence_id in ids:
            entry = found.setdefault(evidence_id, {'dates': set(), 'monthly': set()})
            entry['dates'] |= dates
            entry['monthly'] |= days
    return found


def _apply_review(entry, reviewed):
    """The reviewed draft wins over automatic extraction: move a date (or a monthly day)
    the predecessor corrected, or flag a conflict when the correction is ambiguous."""
    review = reviewed.get(entry['evidence'].id)
    if not review:
        return entry
    if entry['recurrence'] == 'monthly':
        days = review['monthly']
        if not days or entry['day'] in days:
            return entry
        if len(days) == 1:
            day = next(iter(days))
            return dict(entry, day=day, corrected_from=f'매월 {entry["day"]}일',
                        basis=f'원문 매월 {entry["day"]}일 → 인계자 검토본에서 매월 {day}일로 정정')
        return dict(entry, conflict=[f'매월 {d}일' for d in sorted(days)],
                    basis=entry['basis'] + ' · 검토본의 반복 날짜(' + ', '.join(f'매월 {d}일' for d in sorted(days)) + ')와 다름 — 확인 필요')
    dates = review['dates']
    if not dates or entry['due'] in dates:
        return entry
    if len(dates) == 1:
        corrected = next(iter(dates))
        return dict(entry, due=corrected, day=date.fromisoformat(corrected).day, corrected_from=entry['due'],
                    basis=f'원문 날짜 {entry["due"]} → 인계자 검토본에서 {corrected}로 정정')
    return dict(entry, conflict=sorted(dates), basis=entry['basis'] + ' · 검토본의 날짜(' + ', '.join(sorted(dates)) + ')와 다름 — 확인 필요')


def build_brief(evidences, scope_review=None, today=None, year=None, report=None):
    evidences = list(evidences)
    today = today or date.today()
    year = year or today.year
    reviewed = reviewed_dates(report, today) if report else {}
    guide = build_guide(evidences, scope_review, today=today)
    included = selected_evidences(evidences, scope_review)
    reference_ids = ({i['id'] for i in scope_review['items'] if i['bucket'] == BUCKETS[1]}
                     if valid_review(evidences, scope_review) else set())
    active = [e for e in included if e.id not in reference_ids]

    months = {month: [] for month in range(1, 13)}
    monthly, other_years = [], []
    for item in guide['deadlines']:
        due = date.fromisoformat(item['due'])
        entry = {'card': item['card'], 'due': item['due'], 'day': item.get('day', due.day) if item.get('recurrence') == 'monthly' else due.day,
                 'basis': item['date_basis'],
                 'evidence': item['evidence'], 'snippet': mask(tidy(item['evidence'].text[:220])),
                 'recurrence': item.get('recurrence', 'none')}
        entry = _apply_review(entry, reviewed)
        due = date.fromisoformat(entry['due'])
        if entry['recurrence'] == 'yearly' and due.year != year and not entry.get('corrected_from'):
            # '매년 … 2025-11-20': the calendar, the summary and the exported document all use this
            # year's occurrence; the original date stays in the basis for checking.
            applied = date(year, due.month, min(due.day, monthrange(year, due.month)[1]))
            entry.update(due=applied.isoformat(), original_due=due.isoformat(),
                         basis=f'{entry["basis"]} · 매년 반복: 원문 {due.year}. {due.month}. {due.day}. → {year}년 회차')
            due = applied
        if entry['recurrence'] == 'monthly':
            monthly.append(entry)
        elif entry['recurrence'] == 'yearly' or due.year == year:
            months[due.month].append(entry)
        else:
            other_years.append(entry)
    # '매월 31일' read in a 30-day reference month is unresolved in the parser, but it is
    # still a monthly task: keep it, and let month_items mark short months explicitly.
    for item in guide['unresolved_dates']:
        if item.get('recurrence') == 'monthly' and item['evidence'] in active:
            monthly.append(_apply_review({'card': item['card'], 'due': '', 'day': item['day'], 'basis': '매월 반복(확인 필요)',
                                          'evidence': item['evidence'], 'snippet': mask(tidy(item['evidence'].text[:220])),
                                          'recurrence': 'monthly'}, reviewed))
    for items in months.values():
        items.sort(key=lambda x: (x['day'], x['card']))
    monthly.sort(key=lambda x: (x['day'], x['card']))
    from source_kind import classify_sources
    kinds = classify_sources(evidences)
    def tag(entry):
        entry['kind'] = kinds.get(entry['evidence'].filename, ('기타 자료', ''))[0]
        return entry
    for bucket in list(months.values()) + [monthly, other_years]:
        for entry in bucket:
            tag(entry)
    current, past = extract_issues(active, with_lessons=True)
    issues = [tag(issue) for issue in current]
    lessons = [tag(item) for item in past]
    return {'source_kinds': kinds, 'year': year, 'as_of': today.isoformat(), 'scope': guide.get('scope') or (scope_review or {}).get('scope', ''),
            'months': months, 'monthly': monthly, 'other_years': other_years,
            'unresolved_dates': guide['unresolved_dates'],
            'contacts': extract_contacts(active), 'issues': issues, 'lessons': lessons,
            'cards': [c['title'] for c in guide['cards']], 'included_count': len(included),
            'total_count': len(evidences), 'personal_info': personal_info_findings(included),
            'questions': len(guide['questions'])}


def month_items(brief, month):
    """Items to do in a month: dated entries plus every monthly recurrence."""
    last = monthrange(brief['year'], month)[1]
    recurring = []
    for item in brief['monthly']:
        day = min(item['day'], last)   # '매월 31일' -> 2월 28일·4월 30일 (말일)
        note = (f' · {month}월에는 {item["day"]}일이 없어 말일({day}일) 위치에 표시 — 처리 기준 확인 필요'
                if day != item['day'] else '')
        recurring.append(dict(item, due=f'{brief["year"]:04}-{month:02}-{day:02}', day=day, basis=item['basis'] + note))
    return sorted(brief['months'][month] + recurring, key=lambda x: (x['day'], x['card']))


def annual_calendar(brief):
    """One row per month: count and the first few tasks, for an at-a-glance yearly view."""
    rows = []
    for month in range(1, 13):
        items = month_items(brief, month)
        top = [f'{x["day"]}일 {x["card"]}' + (' (매월)' if x['recurrence'] == 'monthly' else '') for x in items[:4]]
        rows.append({'월': f'{month}월', '할 일': len(items), '주요 일정': ' · '.join(top) + (' …' if len(items) > 4 else '')})
    return rows


def calendar_cards(brief, current_month=None):
    """Twelve month cards for the yearly view: dated deadlines first, monthly repeats as a count.
    level 0-3 shades the card by how many dated items the month has (0, 1, 2-3, 4+)."""
    cards = []
    for month in range(1, 13):
        items = month_items(brief, month)
        dated = [x for x in items if x['recurrence'] != 'monthly']
        repeats = len(items) - len(dated)
        cards.append({'month': month, 'count': len(items), 'dated': len(dated), 'repeats': repeats,
                      'top': [(x['day'], x['card']) for x in dated[:3]], 'more': max(0, len(dated) - 3),
                      'level': 0 if not dated else 1 if len(dated) == 1 else 2 if len(dated) <= 3 else 3,
                      'current': month == current_month})
    return cards


def brief_markdown(brief):
    lines = ['# 인수인계 한 장 요약 · 담당자 검토용', '',
             f'기준일 {brief["as_of"]} · 대상 연도 {brief["year"]} · 포함 근거 {brief["included_count"]}/{brief["total_count"]}건', '',
             '> 자료에서 찾은 **검토 후보**입니다. 모든 항목은 출처(파일 · 위치)로 원문을 확인할 수 있으며, 개인정보는 가려서 표시합니다.', '']
    lines += ['## 연간 업무 달력', '', '| 월 | 할 일 | 주요 일정 |', '|---|---|---|']
    lines += [f'| {r["월"]} | {r["할 일"]} | {r["주요 일정"] or "-"} |' for r in annual_calendar(brief)] + ['']
    lines += ['## 월별 할 일', '']
    if brief['monthly']:
        lines += ['### 매월 반복', '']
        lines += [f'- 매월 {x["day"]}일 · {x["card"]} · {x["snippet"]} [근거: {x["evidence"].id}]' for x in brief['monthly']] + ['']
    for month in range(1, 13):
        items = brief['months'][month]
        if items:
            lines.append(f'### {month}월')
            lines += [f'- {x["due"][5:]} · {x["card"]} · {x["snippet"]} ({x["basis"]}) [근거: {x["evidence"].id}]' for x in items]
            lines.append('')
    if brief['other_years']:
        lines += [f'### {brief["year"]}년 외 일정', '']
        lines += [f'- {x["due"]} · {x["card"]} · {x["snippet"]} [근거: {x["evidence"].id}]' for x in brief['other_years']] + ['']
    lines += ['## 협의할 사람·부서', '']
    for c in brief['contacts']:
        roles = ', '.join(c['roles']) or '역할 확인 필요'
        ids = ', '.join(m['evidence'].id for m in c['mentions'])
        lines.append(f'- **{c["name"]}** ({c["kind"]}) · {roles} · 언급 {len(c["mentions"])}건 [근거: {ids}]')
    if not brief['contacts']:
        lines.append('- 자료에서 찾지 못함 · 전임자 확인 필요')
    lines += ['', '## 진행 중인 현안', '']
    for issue in brief['issues']:
        lines.append(f'- [{issue["signal"]}] {issue["snippet"]} [근거: {issue["evidence"].id}]')
    if not brief['issues']:
        lines.append('- 미결 표현이 있는 자료를 찾지 못함 · 현안이 없다는 뜻은 아님')
    if brief.get('lessons'):
        lines += ['', '## 과거 경험·교훈 (현재 현안 아님)', '']
        lines += [f'- {item["snippet"]} [근거: {item["evidence"].id}]' for item in brief['lessons']]
    return '\n'.join(lines) + '\n'
