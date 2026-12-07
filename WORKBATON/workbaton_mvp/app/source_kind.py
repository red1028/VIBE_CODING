"""Tell official documents, personal memos and e-mails apart (rule-based, per file).

A handover should not give a predecessor's private note the same weight as an
approved plan. The classification is a hint shown next to every item; it is never
used to hide anything.
"""
from collections import defaultdict
from pathlib import Path
import re

OFFICIAL, MEMO, MAIL, OTHER = '공식 문서', '개인 메모', '메일', '기타 자료'

MEMO_NAME = re.compile(r'메모|memo|노트|note|개인|낙서|할\s*일|todo|to-do|스크랩|초안\s*메모|정리용', re.I)
OFFICIAL_NAME = re.compile(r'계획|보고|절차|공문|지침|규정|매뉴얼|결과|현황|안내|공고|회의록|협조|시행|기안|품의|훈령|예규|업무\s*분장|사업|예산|집행')
OFFICIAL_TEXT = re.compile(r'수\s*신\s*[:：]|발\s*신\s*[:：]|시\s*행\s*[:：]|붙\s*임|문서\s*번호|결\s*재|기\s*안|관련\s*[:：]|^\s*\d+\.\s|□|○')
MEMO_TEXT = re.compile(r'메모|노트|~함\s*$|기억|헷갈|주의할\s*점|팁|꿀팁|작년에|느낌|제\s*생각', re.M)


def classify_file(filename, texts):
    """Return (kind, reason) for one file from its name and extracted texts."""
    name = Path(filename).name
    suffix = Path(name).suffix.lower()
    body = '\n'.join(texts)[:20000]
    if suffix == '.eml':
        return MAIL, '메일 파일'
    if MEMO_NAME.search(name):
        return MEMO, '파일 이름에 메모·노트 표현'
    if OFFICIAL_NAME.search(name):
        return OFFICIAL, '파일 이름에 계획·보고·지침 등 공식 문서 표현'
    official_hits = len(OFFICIAL_TEXT.findall(body))
    memo_hits = len(MEMO_TEXT.findall(body))
    if official_hits >= 2 and official_hits > memo_hits:
        return OFFICIAL, '본문에 공문 서식 표현(수신·시행·붙임·결재·항목 기호 등)'
    if memo_hits and suffix in ('.txt', '.md'):
        return MEMO, '본문에 개인 메모 표현'
    return OTHER, '형식만으로 구분하기 어려움'


def classify_sources(evidences):
    """{filename: (kind, reason)} for every file behind the given evidences."""
    texts = defaultdict(list)
    for e in evidences:
        texts[e.filename].append(e.text)
    return {name: classify_file(name, items) for name, items in texts.items()}


def needs_official_check(kind):
    return kind in (MEMO, MAIL)
