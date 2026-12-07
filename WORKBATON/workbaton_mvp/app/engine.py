"""Work Baton document extraction, evidence-indexing and grounded drafting."""
from __future__ import annotations
import io, json, re, zipfile, hashlib, posixpath, os
from dataclasses import asdict, dataclass
from pathlib import Path
from defusedxml import ElementTree as ET   # Office/HWPX XML from other people's files: no DTD/entity tricks

SUPPORTED={'.txt','.md','.pdf','.docx','.xlsx','.hwpx','.hwp','.pptx','.eml'}
KEYWORDS={'일정':['매월','매년','분기','기한','마감','까지','월','일','예정'], '현안':['진행','지연','미완료','검토','협의','이슈','요청','대기'], '담당':['담당','연락','협조','부서','책임'], '절차':['절차','승인','제출','검토','등록','확인','결재']}

@dataclass
class Evidence:
    id:str
    filename:str
    location:str
    text:str
    category:str


def _compact(s): return re.sub(r'\s+',' ',s or '').strip()

def content_fingerprint(name, data):
    # Re-analyze existing PDFs once when upgrading from text-only extraction.
    version = b'\0bridge-ocr-hwp5-v1' if Path(name).suffix.lower() in ('.pdf', '.hwp') else b''
    if Path(name).suffix.lower() in ('.hwp', '.hwpx'):
        from kordoc_reader import enabled_for, VERSION
        if enabled_for(Path(name).suffix.lower()):
            version += ('\0kordoc-' + VERSION + '-rows-v2-auto-fallback').encode()
    return hashlib.sha256(data + version).hexdigest()
def _category(text):
    scores={k:sum(1 for term in terms if term in text) for k,terms in KEYWORDS.items()}
    key=max(scores,key=scores.get)
    return key if scores[key] else '기타'

def _read_text(name, data, processing_log=None):
    suffix = Path(name).suffix.lower()
    if suffix in ('.hwp', '.hwpx'):
        if len(data) > 15_000_000:
            raise ValueError('한글 문서의 15MB 처리 한도를 초과했습니다.')
        from kordoc_reader import enabled_for, read_kordoc, configuration_warning
        reason = None
        if os.getenv('BRIDGE_HANGUL_READER', 'auto') == 'auto' and suffix == '.hwpx':
            reason = configuration_warning()
        if not reason:
            try:
                if enabled_for(suffix):
                    return read_kordoc(data, suffix)
            except (ValueError, OSError) as exc:
                if os.getenv('BRIDGE_HANGUL_READER', 'auto') != 'auto':
                    raise
                reason = str(exc)
        if reason:
            if processing_log is not None:
                processing_log.append(f'경고: {name} · {reason} · 기본 파서로 대체 처리합니다. 표 구조·출처 위치를 확인하세요.')
            return [('기본 추출(대체 처리) · ' + location, text)
                    for location, text in _read_text_basic(name, data)]
    return _read_text_basic(name, data, processing_log)


MAIL_ATTACHMENT_LIMIT = 15_000_000


def _strip_html(markup):
    from html import unescape
    markup = re.sub(r'(?is)<(script|style).*?</\1>', ' ', markup)
    markup = re.sub(r'(?i)<br\s*/?>|</p>|</div>|</tr>|</li>', '\n', markup)
    return unescape(re.sub(r'<[^>]+>', ' ', markup))


MAIL_DEPTH = 2          # a forwarded mail inside a forwarded mail is still read


def _read_mail(name, data, depth=0, warnings=None):
    """Standard e-mail (.eml): headers, body, supported attachments and forwarded mails
    (message/rfc822, up to MAIL_DEPTH levels). Attachments that cannot be read are reported
    as warnings — never stored as evidence text, so drafts and AI answers do not use them."""
    from email import policy
    from email.parser import BytesParser
    warnings = warnings if warnings is not None else []
    message = BytesParser(policy=policy.default).parsebytes(data)
    header = ' · '.join(f'{label}: {_compact(str(message.get(key, "")))}' for key, label in
                        (('From', '보낸 사람'), ('To', '받는 사람'), ('Cc', '참조'), ('Date', '날짜'), ('Subject', '제목'))
                        if message.get(key))
    blocks = [('메일 머리글', header)] if header else []
    body = message.get_body(preferencelist=('plain', 'html'))
    if body is not None:
        text = body.get_content()
        if body.get_content_type() == 'text/html':
            text = _strip_html(text)
        blocks += [(f'메일 본문 {i}문단', part.strip()) for i, part in
                   enumerate((p for p in re.split(r'\n\s*\n', text) if p.strip()), 1)]
    for attachment in message.iter_attachments():
        content_type = attachment.get_content_type()
        filename = attachment.get_filename() or ''
        if content_type == 'message/rfc822' or Path(filename).suffix.lower() == '.eml':
            inner_message = attachment.get_content() if content_type == 'message/rfc822' else None
            raw = bytes(inner_message) if inner_message is not None else (attachment.get_payload(decode=True) or b'')
            subject = (inner_message.get('Subject') if inner_message is not None else '') or ''
            label = filename or (f'{_compact(str(subject))[:40]}.eml' if subject else '전달된 메일.eml')
            if depth + 1 > MAIL_DEPTH:
                warnings.append(f'첨부 메일 {label}: {MAIL_DEPTH}단계보다 깊게 전달된 메일이라 읽지 않았습니다.')
                continue
            try:
                inner = _read_mail(label, raw, depth + 1, warnings)
            except Exception as exc:
                warnings.append(f'첨부 메일 {label}: 읽지 못했습니다({friendly_error(exc)}).')
                continue
            blocks += [(f'첨부 메일 {label} · {location}', text) for location, text in inner]
            continue
        suffix = Path(filename).suffix.lower()
        if not filename or suffix not in SUPPORTED:
            if filename and not content_type.startswith('image/'):
                warnings.append(f'첨부 {filename}: 지원하지 않는 형식이라 읽지 않았습니다.')
            continue
        payload = attachment.get_payload(decode=True) or b''
        if len(payload) > MAIL_ATTACHMENT_LIMIT:
            warnings.append(f'첨부 {filename}: 처리 한도(15MB)를 넘어 읽지 않았습니다.')
            continue
        reason = protection_reason(filename, payload)
        if reason:
            warnings.append(f'첨부 {filename}: 보호된 문서 — {reason}')
            continue
        try:
            inner = _read_text_basic(filename, payload)
        except Exception as exc:  # one broken attachment must not lose the mail itself
            warnings.append(f'첨부 {filename}: 읽지 못했습니다({friendly_error(exc)}).')
            continue
        blocks += [(f'첨부 {filename} · {location}', text) for location, text in inner]
    if not blocks:
        raise ValueError('메일에서 읽을 수 있는 내용이 없습니다.')
    return blocks


def _read_text_basic(name, data, processing_log=None):
    suffix = Path(name).suffix.lower()
    if suffix == '.eml':
        warnings = []
        blocks = _read_mail(name, data, 0, warnings)
        if processing_log is not None:
            processing_log.extend(f'경고: {name} · {w}' for w in warnings)
        return blocks
    if suffix in ('.txt','.md'):
        encodings = ('utf-16',) if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','cp949')
        for enc in encodings:
            try:return [(f"{i+1}행",line) for i,line in enumerate(data.decode(enc).splitlines()) if line.strip()]
            except UnicodeDecodeError:pass
        raise ValueError('텍스트 인코딩을 읽을 수 없습니다')
    if suffix=='.pdf':
        from pdf_reader import read_pdf
        return read_pdf(data)
    if suffix=='.hwp':
        from hwp_reader import read_hwp
        return read_hwp(data)
    if suffix=='.docx':
        from docx import Document
        d=Document(io.BytesIO(data))
        blocks=[(f'{i+1}번째 문단',p.text) for i,p in enumerate(d.paragraphs) if p.text.strip()]
        for ti,t in enumerate(d.tables):
            for ri,row in enumerate(t.rows):
                blocks.append((f'표{ti+1} {ri+1}행',' | '.join(c.text for c in row.cells)))
        return blocks
    if suffix=='.pptx':
        blocks=[]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(item.file_size for item in z.infolist())>150_000_000:
                raise ValueError('PPTX 내부 크기가 처리 한도를 초과했습니다.')
            slide_names=sorted([name for name in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',name)],
                               key=lambda name:int(re.search(r'slide(\d+)\.xml$',name).group(1)))
            if 'ppt/presentation.xml' in z.namelist() and 'ppt/_rels/presentation.xml.rels' in z.namelist():
                rels=ET.fromstring(z.read('ppt/_rels/presentation.xml.rels'))
                targets={r.get('Id'):posixpath.normpath('ppt/'+r.get('Target','')) if not r.get('Target','').startswith('/') else r.get('Target').lstrip('/')
                         for r in rels if r.get('TargetMode')!='External'}
                presentation=ET.fromstring(z.read('ppt/presentation.xml'))
                ordered=[]
                for node in presentation.iter():
                    if node.tag.split('}')[-1]=='sldId':
                        relationship=next((value for key,value in node.attrib.items() if key.endswith('}id')),None)
                        target=targets.get(relationship)
                        if target in slide_names:ordered.append(target)
                if ordered:slide_names=ordered
            if len(slide_names)>500:raise ValueError('PPTX는 500장 이하로 나눠 등록하세요.')
            for number,name in enumerate(slide_names,1):
                slide=ET.fromstring(z.read(name))
                paragraph=0
                for node in slide.iter():
                    if node.tag.split('}')[-1]!='p':continue
                    text=''.join(t.text or '' for t in node.iter() if t.tag.split('}')[-1]=='t').strip()
                    if text:
                        paragraph+=1;blocks.append((f'슬라이드 {number} · {paragraph}번째 문단',text))
        return blocks
    if suffix=='.xlsx':
        from openpyxl import load_workbook
        w=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
        blocks=[]
        for sh in w:
            for ri,row in enumerate(sh.iter_rows(values_only=True),1):
                v=' | '.join(str(c) if c is not None else '' for c in row)
                if v.strip(' |'):blocks.append((f'{sh.title}!{ri}행',v))
        w.close()
        return blocks
    if suffix=='.hwpx':
        blocks=[]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(item.file_size for item in z.infolist()) > 150_000_000:
                raise ValueError('HWPX 내부 크기가 처리 한도를 초과했습니다.')
            if any(item.file_size > 32_000_000 for item in z.infolist() if item.filename.lower().endswith('.xml')):
                raise ValueError('HWPX XML 크기가 처리 한도를 초과했습니다.')
            names=sorted([n for n in z.namelist() if re.search(r'Contents/section\d+\.xml$',n,re.I)])
            for n in names:
                root=ET.fromstring(z.read(n))
                idx=0
                for p in root.iter():
                    if p.tag.split('}')[-1] != 'p':continue
                    texts=[e.text for e in p.iter() if e.tag.split('}')[-1]=='t' and e.text]
                    value=_compact(' '.join(texts))
                    if value:
                        idx+=1;blocks.append((f'{Path(n).stem} {idx}문단',value))
        return blocks
    raise ValueError(f'지원하지 않는 형식: {suffix}')

# What each format's bytes start with. Agency DRM (문서보안) replaces a document with an
# encrypted wrapper, so the content no longer matches the file name.
SIGNATURES = {'.docx': b'PK', '.xlsx': b'PK', '.pptx': b'PK', '.hwpx': b'PK', '.pdf': b'%PDF', '.hwp': b'\xd0\xcf\x11\xe0'}
OLE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def protection_reason(name, data):
    """Plain-language reason when a file is password-protected or DRM-wrapped; None if it looks normal."""
    suffix = Path(name).suffix.lower()
    expected = SIGNATURES.get(suffix)
    if not expected or not data:
        return None
    head = data[:1024]
    if (suffix == '.pdf' and expected in head) or head.startswith(expected):
        return None
    if suffix in ('.docx', '.xlsx', '.pptx') and head.startswith(OLE):
        return '암호가 걸린 오피스 문서로 보입니다. 원본 프로그램에서 암호를 해제한 사본을 넣어 주세요.'
    return (f'파일 이름은 {suffix} 문서인데 내용이 그 형식이 아닙니다. 문서보안(DRM)으로 암호화되었거나 손상된 파일일 수 있습니다. '
            '기관 문서보안 프로그램에서 해제(복호화)한 사본이나 PDF로 저장한 사본을 넣어 주세요.')


def friendly_error(exc):
    """Plain language for common file failures; the original type stays for support."""
    kind = type(exc).__name__
    if kind in ('BadZipFile', 'FileDataError', 'EmptyFileError', 'ParseError', 'KeyError', 'error'):
        return f'파일이 손상되었거나 끝까지 저장되지 않은 것 같습니다. 원본 프로그램에서 열어 다시 저장한 사본을 넣어 주세요. [{kind}]'
    if isinstance(exc, MemoryError):
        return '파일이 너무 커서 읽지 못했습니다. 문서를 나눠서 넣어 주세요.'
    if isinstance(exc, ValueError):
        return str(exc)
    return f'{kind}: {exc}'


def extract(files, namespace=''):
    """files: sequence of (filename, bytes); returns (evidences, processing log).
    namespace: a stable identity of where the files are registered (e.g. a source root), so the same
    file in two registered folders gets different evidence IDs. Empty keeps the original IDs."""
    evidences=[]; log=[]; seen=set()
    for name,data in files:
        if Path(name).suffix.lower() not in SUPPORTED:
            log.append(f'건너뜀: {name} (미지원 형식)');continue
        reason=protection_reason(name,data)
        if reason:
            log.append(f'오류: {name} (보호된 문서: {reason})');continue
        try:
            blocks=_read_text(name,data,log)
            count=0;repeated=0
            for location,text in blocks:
                # separate plain-text paragraphs and long extracts for usable source granularity
                sections=re.split(r'\n\s*\n',text) if location=='본문' else [text]
                for j,part in enumerate(sections):
                    clean=_compact(part)
                    if len(clean)<4:continue
                    # Limit huge single elements while preserving location
                    pieces=[clean[x:x+1100] for x in range(0,len(clean),1100)]
                    for k,piece in enumerate(pieces):
                        seed=(f'{namespace}\0' if namespace else '')+f'{name}\0{location}\0{j}\0{k}\0{piece}'
                        token=hashlib.sha256(seed.encode()).hexdigest()[:12]
                        if token in seen:
                            # The ID hashes name, place and text: a repeat is the same evidence given twice
                            # (same file uploaded twice). One copy keeps every evidence ID unique.
                            repeated+=1;continue
                        seen.add(token)
                        loc=location+(f' 단락{j+1}' if len(sections)>1 else '')+(f' 부분{k+1}' if len(pieces)>1 else '')
                        evidences.append(Evidence(f'E-{token}',name,loc,piece,_category(piece)))
                        count+=1
            if repeated and not count:
                log.append(f'건너뜀: {name} (이미 넣은 같은 파일과 내용이 같아 중복으로 제외)');continue
            if not count:
                raise ValueError('추출 가능한 텍스트 근거가 없습니다. 원문과 파일 형식을 확인하세요.')
            log.append(f'처리: {name} ({count}개 근거'+(f', 중복 {repeated}개 제외' if repeated else '')+')')
        except Exception as exc:
            log.append(f'오류: {name} ({friendly_error(exc)})')
    return evidences,log

def draft(evidences):
    groups={name:[] for name in [*KEYWORDS,'기타']}
    for e in evidences:groups[e.category].append(e)
    lines=['# 해빈살려 — 인수인계 초안','', '> 자동 추출된 **검토 전 초안**입니다. 사실관계와 최신 상태를 전임자가 확인해야 합니다.','']
    sections=[('주요 일정','일정'),('진행 중 현안','현안'),('담당·협의 관계','담당'),('업무 처리 절차','절차'),('추가 확인 항목','기타')]
    for heading,cat in sections:
        lines.extend([f'## {heading}',''])
        items=groups[cat][:DRAFT_PER_CATEGORY]
        if not items:lines.extend(['- 추출된 내용 없음 — 전임자 확인 필요','']);continue
        for e in items:
            clipped=e.text[:DRAFT_CHARS]+('…' if len(e.text)>DRAFT_CHARS else '')
            lines.append(f'- {clipped}  **[근거: {e.id}]**')
        lines.append('')
    lines.extend(['## 전임자 확인 체크리스트','','- [ ] 일정과 마감일의 기준연도 및 유효성 검증','- [ ] 주요 담당자 및 연락처 최신성 확인','- [ ] 미결 현안과 후속 조치 확인','- [ ] 내용 누락과 문서 간 충돌 확인'])
    return '\n'.join(lines)

DRAFT_PER_CATEGORY = 30
DRAFT_CHARS = 350


def draft_coverage(evidences):
    """How much of the evidence the automatic draft holds (same limits as draft())."""
    from collections import Counter
    counts = Counter(e.category if e.category in KEYWORDS else '기타' for e in evidences)
    included = sum(min(n, DRAFT_PER_CATEGORY) for n in counts.values())
    groups = {}
    for e in evidences:
        groups.setdefault(e.category if e.category in KEYWORDS else '기타', []).append(e)
    clipped = sum(len(e.text) > DRAFT_CHARS for items in groups.values() for e in items[:DRAFT_PER_CATEGORY])
    return {'total': len(evidences), 'included': included, 'omitted': len(evidences) - included, 'clipped': clipped}


def search_evidence(query,evidences,limit=5):
    from collections import Counter
    def terms(s):
        words=re.findall(r'[가-힣A-Za-z0-9]{2,}',s.lower())
        return set(words) | {w[i:i+2] for w in words for i in range(len(w)-1)}
    from date_candidates import month_request, parse_date_candidates
    from datetime import date
    requested = month_request(query)
    if requested:
        year, month = requested
        dated_hits = []
        for evidence in evidences:
            candidates = parse_date_candidates(evidence.text, reference_date=date(year, month, 1))
            if any(item['due_date'] and item['month'] == month
                   and (item['year'] == year or item['recurrence'] == 'yearly' and item['year'] <= year)
                   for item in candidates):
                dated_hits.append(evidence)
        return dated_hits[:limit]
    q=terms(query)
    if not q:return []
    hits=[]
    for e in evidences:
        t=terms(e.text)
        score=len(q & t) / (len(q)**0.5 * max(len(t),1)**0.5)
        if score>0:hits.append((score,e))
    return [e for score,e in sorted(hits,key=lambda x:-x[0])[:limit]]

def answer(query,evidences):
    hits=search_evidence(query,evidences)
    if not hits:return '자료에서 질문과 일치하는 근거를 찾지 못했습니다. 전임자에게 확인하세요.',[]
    lines=['**근거 문서에서 검색된 내용** (해석·확정은 사용자 검토 필요):']
    for e in hits:
        lines.append(f'- {e.text[:450]}  **[{e.id}]**')
    return '\n'.join(lines),hits

def export_docx(markdown):
    from docx import Document
    d=Document()
    for line in markdown.splitlines():
        if line.startswith('## '):d.add_heading(line[3:],level=2)
        elif line.startswith('# '):d.add_heading(line[2:],level=1)
        elif line.startswith('- '):d.add_paragraph(line[2:],style='List Bullet')
        elif line.strip():d.add_paragraph(line.replace('**','').replace('> ',''))
    buf=io.BytesIO();d.save(buf);return buf.getvalue()

def evidences_json(evidences):return json.dumps([asdict(x) for x in evidences],ensure_ascii=False,indent=2)
