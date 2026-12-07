"""Calendar candidates with explicit assumptions; never register or shift tasks silently."""
from datetime import date
import re

FULL = re.compile(r'(?<!\d)(20\d{2})\s*(?:[-./]|년)\s*(1[0-2]|0?[1-9])\s*(?:[-./]|월)\s*(3[01]|[12]\d|0?[1-9])(?:\s*일)?(?!\d)')
MONTH_DAY = re.compile(r'(?<!\d)(1[0-2]|0?[1-9])\s*월\s*(3[01]|[12]\d|0?[1-9])\s*일(?!\d)')
# Official-document short form without a year: "11. 11.", "11.11.까지", "(10.26.)".
# Version numbers (4.24.47) and decimals are excluded by the surrounding guards.
DOT_MONTH_DAY = re.compile(r'(?<![\d.])(?<!\d\.\s)(1[0-2]|0?[1-9])\.\s?(3[01]|[12]\d|0?[1-9])\.(?!\d)(?!\s?\d+\.)')
MONTHLY = re.compile(r'매월\s*(3[01]|[12]\d|0?[1-9])\s*일(?!\d)')


def parse_date_candidates(text, reference_date=None, reference_year=None):
    reference_date = reference_date or date.today()
    year = reference_year if reference_year is not None else reference_date.year
    if not isinstance(year, int) or not 1900 <= year <= 2200:
        raise ValueError('검토 기준 연도는 1900~2200년으로 지정해 주세요.')
    items, occupied = [], []

    def add(match, y, m, d, recurrence, basis, inferred_year=False, inferred_month=False):
        try:
            due = date(y, m, d).isoformat()
        except ValueError:
            due = None
            basis += ' · 유효한 날짜가 아니므로 원문·회차 확인 필요'
        items.append({'due_date': due, 'recurrence': recurrence, 'basis': basis,
                      'year_inferred': inferred_year, 'month_inferred': inferred_month,
                      'original': match.group(), 'start': match.start(), 'end': match.end(),
                      'year': y, 'month': m, 'day': d})
        occupied.append(match.span())

    def yearly_before(match):
        before = text[max(0, match.start()-30):match.start()]
        return bool(re.search(r'(매년|매해|연례|연간)[^.!?。\n]{0,24}$', before))

    for match in FULL.finditer(text):
        yearly = yearly_before(match)
        add(match, *map(int, match.groups()), 'yearly' if yearly else 'none',
            '원문 연도·월·일' + (' · 매년 반복 추정(확인 필요)' if yearly else ''))
    for match in MONTHLY.finditer(text):
        if any(a < match.end() and match.start() < b for a, b in occupied):
            continue
        # An invalid day for the reference month stays unresolved here (no silent correction);
        # month-by-month display is decided in the handover brief with an explicit note.
        add(match, year, reference_date.month, int(match.group(1)), 'monthly',
            f'매월 반복 · 검토 기준월 {year:04}-{reference_date.month:02} 적용(확인 필요)', True, True)
    for match in [*MONTH_DAY.finditer(text), *DOT_MONTH_DAY.finditer(text)]:
        if any(a < match.end() and match.start() < b for a, b in occupied):
            continue
        yearly = yearly_before(match)
        add(match, year, *map(int, match.groups()), 'yearly' if yearly else 'none',
            f'연도 없음 · 검토 기준연도 {year} 적용(확인 필요)' + (' · 매년 반복 추정' if yearly else ''), True)
    return sorted(items, key=lambda item: item['start'])


def month_request(query, today=None):
    match = re.search(r'(?<!\d)(1[0-2]|0?[1-9])\s*월', query)
    if not match or not re.search(r'할\s*일|해야|일정|마감|업무|예정', query):
        return None
    year = re.search(r'(20\d{2})\s*년', query)
    return (int(year.group(1)) if year else (today or date.today()).year, int(match.group(1)))
