"""Synthetic starter documents. Building the demo never writes to the knowledge DB.

Every file is fictional and says so. Each one exists to let a first-time user try a
specific feature (see DEMO_TOUR): mixed formats, scope filtering (old version,
unrelated notice), official short dates ("11. 20."), people/departments, open
issues, and personal-information detection (an obviously fake 010-0000-0000).
"""
from datetime import date, timedelta
import io

DEMO_QUESTIONS = (
    '월간 보고서 제출 마감은 언제인가요?',
    '구매 요청은 어떤 순서로 처리하나요?',
    '교육 준비에서 아직 확인할 일은 무엇인가요?',
    '강사 섭외는 누구와 협의하나요?',
    '예산 집행 실적은 언제까지 어디에 보고하나요?',
)

# Prefilled values for the scope-filtering walkthrough.
DEMO_SCOPE = {'scope': '신입직원 교육 운영', 'keywords': '교육, 강사, 교육생', 'exclusions': '동호회'}

# What to try, in order. Shown on the handover screen during the demo and in the manual.
DEMO_TOUR = (
    ('한 장 요약', '‘한 장 요약’ 탭', '월별 할 일·협의할 사람·진행 중인 현안이 근거와 함께 정리됩니다. 전임자 메모의 가짜 전화번호가 가려지는 것도 확인하세요.'),
    ('업무 범위 선별', '‘예시 업무 범위로 선별해 보기’ 버튼(결과는 화면 아래 ‘초안 다듬기’)', '교육 업무만 고르면 동호회 공지는 제외 후보, 구버전 계획은 날짜가 달라 확인 필요로 분류됩니다.'),
    ('업무 길잡이·전임자 인터뷰', '‘업무 길잡이’ 탭', '이번 주 일정과 업무별 카드, 자료에 빠진 내용을 묻는 질문이 나옵니다. 답을 적어 저장해 보세요(체험 중에는 이 PC에 저장하지 않음).'),
    ('자료에 질문하기', '‘자료에 질문하기’ 탭의 예시 질문', '내장 AI가 근거 번호를 붙여 답하고, 글자가 생성되는 대로 표시됩니다.'),
    ('검토·수정과 전달', '‘내용 확인·수정’과 ‘출처 확인·파일 받기’ 탭', '초안을 고쳐 확인 완료로 표시하고 DOCX·Markdown·근거 JSON으로 내려받습니다.'),
)


def _docx(paragraphs, table):
    from docx import Document
    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    grid = document.add_table(rows=len(table), cols=len(table[0]))
    for r, row in enumerate(table):
        for c, value in enumerate(row):
            grid.cell(r, c).text = value
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _xlsx(rows):
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = '집행현황'
    for row in rows:
        sheet.append(row)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def _mail(subject, sender, to, sent, body, attachments=()):
    from email.message import EmailMessage
    from email.utils import format_datetime
    from datetime import datetime, time, timezone, timedelta as delta
    message = EmailMessage()
    message['From'], message['To'], message['Subject'] = sender, to, subject
    message['Date'] = format_datetime(datetime.combine(sent, time(9, 30), timezone(delta(hours=9))))
    message.set_content(body)
    for filename, data in attachments:
        message.add_attachment(data, maintype='text', subtype='plain', filename=filename)
    return bytes(message)


def sample_documents(today=None):
    today = today or date.today()
    deadline = (today + timedelta(days=7)).isoformat()
    training = (today + timedelta(days=10)).isoformat()
    old_training = (today - timedelta(days=40)).isoformat()
    report_due = today + timedelta(days=14)
    short_due = f'{report_due.month}. {report_due.day}.'          # official short form
    lecturer_due = today + timedelta(days=5)
    lecturer_text = f'{lecturer_due.month}월 {lecturer_due.day}일'   # month-day without year
    mail_due = today + timedelta(days=6)                          # short date with a time
    return [
        ('체험용_월간보고.txt', (
            '가상 업무자료입니다. 실제 기관의 업무나 일정이 아닙니다.\n'
            f'월간 보고서 제출 마감은 {deadline}입니다. 실적표와 예산 사용 내역을 첨부합니다.\n'
            '월간 보고서 담당은 가상담당자이며, 운영팀과 실적을 확인합니다.\n'
            '월간 보고서 작성 절차는 실적 취합 → 예산 내역 대조 → 팀장 검토 → 제출입니다.'
        ).encode('utf-8')),
        ('체험용_구매절차.txt', (
            '가상 구매 업무의 절차 안내입니다.\n'
            '구매 요청 처리 절차는 요청서 등록 → 예산 확인 → 담당자 검토 → 결재 → 발주입니다.\n'
            '구매 요청서에는 품목, 수량, 사용 목적을 작성합니다. 예산 검토는 가상회계팀에 요청합니다.'
        ).encode('utf-8')),
        ('체험용_교육준비.txt', (
            '가상 교육 준비 현황입니다. 실제 행사가 아닙니다.\n'
            f'교육 예정일은 {training}이며, 교육 장소 예약은 완료되었습니다.\n'
            '교육 준비 중 아직 확인할 일은 참석자 명단 확정과 강의자료 검토입니다.\n'
            '교육 강의자료는 가상교육팀과 협의 중이며, 최종 자료를 받은 뒤 참석자에게 안내합니다.'
        ).encode('utf-8')),
        ('체험용_교육운영계획.docx', _docx([
            '가상 신입직원 교육 운영 계획(체험용)입니다. 실제 기관 계획이 아닙니다.',
            '교육 목적은 신규 임용자가 기관 업무 절차와 보안 수칙을 첫 달 안에 익히도록 하는 것입니다.',
            f'강사 섭외는 {lecturer_text}까지 마쳐야 하며, 인사혁신처 가상인재개발과 김가상 사무관과 협의 중입니다.',
            f'교육 결과 보고는 {short_due}까지 총무과에 제출합니다. 결과 보고 양식은 공유폴더 서식함에 있습니다.',
            '교육생 만족도 조사는 교육 종료 후 3일 이내 실시하며, 결과는 국장 결재 후 기획재정부 가상협력관에 송부합니다.',
        ], [
            ['구분', '내용', '담당', '비고'],
            ['교육 장소', '본관 대회의실', '총무과', '예약 완료'],
            ['강사 섭외', '외부 강사 2명', '가상교육팀', '협의 중'],
            ['교재 인쇄', '교육생 40명분', '운영지원과 박가상 주무관', '수량 미정'],
        ])),
        ('체험용_예산집행현황.xlsx', _xlsx([
            ['항목', '예산(천원)', '집행(천원)', '담당', '비고'],
            ['교육 운영비', 12000, 4800, '가상교육팀', '강사료 지급 대기'],
            ['교재 인쇄비', 3000, 0, '운영지원과', '견적 검토 중'],
            ['월간 실적 보고', '', '', '회계과', '매월 10일까지 회계과에 집행 실적 보고'],
            ['3분기 정산', '', '', '가상회계팀', '정산 미완료 · 증빙 2건 보완 필요'],
        ])),
        ('체험용_전임자메모.md', (
            '# 전임자 메모 (가상·체험용)\n\n'
            '- 결과 보고서는 제출 전에 팀장님께 먼저 구두로 공유하면 반려가 줄어듭니다.\n'
            '- 작년에 교재 수량을 늦게 확정해서 인쇄가 지연된 적이 있습니다. 수량은 미리 확정하세요.\n'
            '- 가상교육팀 담당자 연락처: 010-0000-0000 (체험용 가짜 번호)\n'
            '- 강사료 지급은 회계과 확인 후 진행하며 아직 서류 1건이 대기 중입니다.\n'
        ).encode('utf-8')),
        ('체험용_구버전_교육계획.txt', (
            '가상 교육 계획 구버전입니다(이전 버전, 참고용).\n'
            f'교육 예정일은 {old_training}이며, 교육 장소 예약은 완료되었습니다.\n'
            '이전 교육은 처리 완료된 교육으로 과거 사례 참고용입니다.'
        ).encode('utf-8')),
        ('체험용_협조메일_강사섭외.eml', _mail(
            '[협조] 신입직원 교육 강사 섭외 결과 회신 요청(가상·체험용)',
            '가상교육팀 <edu-team@example.invalid>', '운영지원과 교육담당 <hr-edu@example.invalid>', today - timedelta(days=2),
            '가상 업무 메일입니다. 실제 기관의 메일이 아닙니다.\n\n'
            f'신입직원 교육 강사 섭외 결과를 {mail_due.month}. {mail_due.day}. 18:00까지 회신 부탁드립니다.\n\n'
            '강사료 지급 기준은 회계과와 협의 중이며, 확정되면 다시 안내드리겠습니다.\n\n'
            '첨부한 후보 명단을 확인해 주세요.',
            [('강사_후보_명단.txt', ('강사 후보 명단(가상)\n'
                                  '1순위 외부 강사 A: 보안 수칙 강의 가능, 일정 협의 중\n'
                                  '2순위 외부 강사 B: 업무 절차 강의 가능, 회신 대기').encode('utf-8'))])),
        ('체험용_동호회공지.txt', (
            '가상 사내 동호회 공지입니다. 업무와 무관한 자료입니다.\n'
            '등산 동호회 정기 산행은 다음 달 첫째 주 토요일이며 참가 신청은 동호회 게시판에 남겨 주세요.'
        ).encode('utf-8')),
    ]


DEMO_README = """해빈살려 모의데이터 (가상·체험용)

이 폴더의 파일은 모두 가상으로 만든 업무자료입니다. 실제 기관·사람·일정이 아닙니다.
전화번호 010-0000-0000은 개인정보 감지 기능을 보여주기 위한 가짜 번호입니다.

사용 방법
1. 해빈살려 실행 → 왼쪽 메뉴 ‘① 자료 넣기’
2. ‘폴더째 가져오기’로 이 폴더를 선택하거나, ‘파일 선택 · 간편 시작’에서 파일 또는 이 ZIP을 올립니다.
3. ‘선택한 자료로 초안 만들기’ → ‘② 인수인계서 확인·전달’에서 한 장 요약·업무 길잡이·질문·내보내기를 확인합니다.
4. 업무 범위 선별 예시: 인수받을 업무 ‘신입직원 교육 운영’, 핵심어 ‘교육, 강사, 교육생’, 제외할 주제 ‘동호회’

파일과 확인할 기능
- 체험용_교육운영계획.docx  : 표, 공문서 날짜(예: 11. 21.), 연도 없는 날짜, 부서·담당자
- 체험용_예산집행현황.xlsx  : 매월 반복 일정, 미완료 현안
- 체험용_전임자메모.md      : 실무 주의사항, 개인정보(가짜 번호) 감지
- 체험용_협조메일_강사섭외.eml : 메일(머리글·본문)과 첨부파일 읽기, 시간이 붙은 공문 날짜
- 체험용_구버전_교육계획.txt : 날짜가 다른 구버전 → ‘확인 필요’
- 체험용_동호회공지.txt     : 업무와 무관 → ‘제외 후보’
- 체험용_월간보고.txt / 체험용_구매절차.txt / 체험용_교육준비.txt : 일정·절차·현안 기본 예시

날짜는 자료를 만든 날 기준으로 7~14일 뒤가 되도록 생성되었습니다(생성일: {created}).
"""


def demo_readme_html(today=None):
    """The guide is HTML on purpose: WorkBaton does not import .html, so the guide
    never becomes handover evidence when the folder or ZIP is imported as-is."""
    from html import escape
    text = DEMO_README.format(created=(today or date.today()).isoformat())
    return ('<!doctype html><meta charset="utf-8"><title>해빈살려 모의데이터 안내</title>'
            '<pre style="font:15px/1.7 sans-serif;white-space:pre-wrap;max-width:760px;margin:40px auto">'
            + escape(text) + '</pre>').encode('utf-8')


def demo_zip(today=None):
    """All demo documents plus a short guide, as one ZIP (bytes)."""
    import zipfile
    today = today or date.today()
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('해빈살려_모의데이터/읽어주세요.html', demo_readme_html(today))
        for name, data in sample_documents(today):
            archive.writestr(f'해빈살려_모의데이터/{name}', data)
    return output.getvalue()
