"""Official-style handover document (인수인계서) in Markdown, DOCX and HWPX.

One Markdown manuscript is the single source, so the three formats carry the same
content. Personal-information masking is applied to the manuscript once, so every
format is masked identically. HWPX is written by the pinned, offline kordoc engine.
"""
from __future__ import annotations
from collections import Counter
from datetime import date
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from handover_brief import build_brief, mask, month_items, personal_info_findings

WRITER_TIMEOUT = 60


def _cell(value, limit=160, empty='-'):
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    text = re.sub(r'\|(\s*\|)+', '|', text).strip(' |')      # empty spreadsheet cells
    text = re.sub(r'^-\s+', '', text)                          # memo bullet markers
    text = text.replace('|', '／')
    return (text[:limit] + '…') if len(text) > limit else (text or empty)


def _table(header, rows, empty='-'):
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    lines += ['| ' + ' | '.join(_cell(v, empty=empty) for v in row) + ' |' for row in rows]
    return lines


GENERATED_TITLE = '# 해빈살려 — 인수인계 초안'
LEGACY_TITLES = ('# AI 업무바통 — 인수인계 초안',)       # drafts saved before the rename
GENERATED_NOTICE = '> 자동 추출된 **검토 전 초안**입니다.'


def _body_from_report(report):
    """Reuse the predecessor-reviewed draft verbatim; only the generated title and the
    generated 'draft' notice are dropped, and headings are nested under section 2.
    Anything the predecessor wrote (quotes, own headings) is kept."""
    lines = []
    for line in (report or '').splitlines():
        if line.strip() in (GENERATED_TITLE, *LEGACY_TITLES) or line.startswith(GENERATED_NOTICE):
            continue
        heading = re.match(r'^(#{1,6})\s+(.*)$', line)
        if heading:
            lines.append('#' * min(6, max(3, len(heading.group(1)) + 1)) + ' ' + heading.group(2))   # under section 2
        else:
            lines.append(line)
    text = '\n'.join(lines).strip()
    return text or '- 작성된 인수인계 본문이 없습니다.'


def official_markdown(report, evidences, scope_review=None, notes=(), meta=None, today=None, mask_pii=True):
    """Build the manuscript. meta: dept, scope, giver, receiver, witness (all optional)."""
    meta = {k: (v or '').strip() for k, v in (meta or {}).items()}
    today = today or date.today()
    brief = build_brief(evidences, scope_review, today=today, report=report)
    scope = meta.get('scope') or brief.get('scope') or ''
    lines = ['# 업무 인수인계서', '',
             f'> {scope or "담당 업무"}의 일정·협의처·현안과 근거 자료를 정리하여 후임자가 업무를 바로 이어받도록 하고자 함', '']
    lines += _table(['구분', '내용'], [
        ('소속', meta.get('dept') or ''),
        ('인수인계 업무', scope or '자료 전체'),
        ('인계자', meta.get('giver') or ''),
        ('인수자', meta.get('receiver') or ''),
        ('작성일', f'{today.year}. {today.month}. {today.day}.'),
        ('근거 자료', f'{len({e.filename for e in evidences})}개 파일 · 포함 근거 {brief["included_count"]}/{brief["total_count"]}건'),
    ])
    lines += ['', '## 1. 한눈에 보기', '']
    lines += ['### 가. 월별 할 일', '']
    rows, past = [], []
    for item in brief['monthly']:
        note = '[개인 메모·공식 확인 필요] ' if item.get('kind') == '개인 메모' else '[메일·공식 확인 필요] ' if item.get('kind') == '메일' else ''
        if item.get('corrected_from'):
            note += f'[인계자 검토본 정정 · 원문 {item["corrected_from"]}] '
        elif item.get('conflict'):
            note += '[검토본 날짜와 다름 · 확인 필요] '
        rows.append((f'매월 {item["day"]}일', item['card'], note + item['snippet'], item['evidence'].id))
    dated = [item for month in range(1, 13) for item in brief['months'][month]] + brief['other_years']
    for item in sorted(dated, key=lambda x: x['due']):
        due = date.fromisoformat(item['due'])
        note = '[개인 메모·공식 확인 필요] ' if item.get('kind') == '개인 메모' else '[메일·공식 확인 필요] ' if item.get('kind') == '메일' else ''
        if item.get('corrected_from'):
            original = date.fromisoformat(item['corrected_from'])
            note += f'[인계자 검토본 정정 · 원문 {original.year}. {original.month}. {original.day}.] '
        elif item.get('conflict'):
            note += '[검토본 날짜와 다름 · 확인 필요] '
        row = (f'{due.year}. {due.month}. {due.day}.', item['card'], note + item['snippet'], item['evidence'].id)
        (past if due < today else rows).append(row)
    lines += _table(['일자', '업무', '내용', '근거'], rows) if rows else ['- 앞으로의 날짜가 있는 할 일을 자료에서 찾지 못했습니다. 인계자가 확인해 기재합니다.']
    if past:
        lines += ['', f'※ 기준일({today.year}. {today.month}. {today.day}.) 이전 일정 {len(past)}건은 처리 여부를 확인합니다.', '']
        lines += _table(['일자', '업무', '내용', '근거'], past)
    lines += ['', '### 나. 협의할 사람·부서', '']
    contacts = [(c['name'], c['kind'], ', '.join(c['roles']) or '확인 필요',
                 ', '.join(m['evidence'].id for m in c['mentions'][:3])) for c in brief['contacts'][:20]]
    lines += _table(['사람·부서', '구분', '역할', '근거'], contacts) if contacts else ['- 자료에서 찾지 못했습니다. 인계자가 확인해 기재합니다.']
    lines += ['', '### 다. 진행 중인 현안·미결 사항', '']
    issues = [(i['signal'] + (f' ({i["kind"]})' if i.get('kind') in ('개인 메모', '메일') else ''), i['snippet'], i['evidence'].id)
              for i in brief['issues'][:20]]
    lines += _table(['상태', '내용', '근거'], issues) if issues else ['- 미결 표현이 있는 자료를 찾지 못했습니다. 현안이 없다는 뜻은 아닙니다.']
    if brief.get('lessons'):
        lines += ['', '### 라. 과거 경험·교훈 (현재 현안 아님)', '']
        lines += _table(['내용', '근거'], [(i['snippet'], i['evidence'].id) for i in brief['lessons'][:20]])
    lines += ['', '## 2. 인수인계 내용 (인계자 검토본)', '', _body_from_report(report), '']
    lines += ['## 3. 인계자 보충 설명', '']
    if notes:
        for note in notes:
            lines += [f'### {note["question"]}', '', note['answer'].strip(), '',
                      f'- 작성: {note["author"]} (자기기입) · {note["updated_at"]}', '']
    else:
        lines += ['- 기록된 보충 설명이 없습니다.', '']
    lines += ['## 4. 관련 자료 목록', '']
    counts = Counter(e.filename for e in evidences)
    kinds = brief['source_kinds']
    lines += _table(['번호', '파일', '자료 구분', '근거 수'],
                    [(n, Path(name).name, kinds.get(name, ('기타 자료', ''))[0], counts[name]) for n, name in enumerate(sorted(counts), 1)])
    lines += ['', '※ 자료 구분은 파일 이름·서식으로 추정한 것입니다. 개인 메모·메일의 내용은 공식 문서로 확인한 뒤 활용합니다.']
    lines += ['', '## 5. 인수인계 확인', '',
              '위와 같이 업무를 인계·인수하였음을 확인합니다.', '']
    lines += _table(['구분', '소속·직위', '성명', '서명'], [
        ('인계자', meta.get('dept') or '', meta.get('giver') or '', ''),
        ('인수자', meta.get('dept') or '', meta.get('receiver') or '', ''),
        ('확인자', '', meta.get('witness') or '', ''),
    ], empty=' ')   # blank cells for handwritten signatures
    lines += ['', '※ 각 항목의 ‘출처’는 원문 파일과 위치입니다. 자동 정리된 내용은 인계자가 검토한 후 활용합니다.']
    text = readable_sources('\n'.join(lines) + '\n', evidences)
    return mask(text) if mask_pii else text


EVIDENCE_ID = re.compile(r'\bE-[A-Za-z0-9_-]{6,}\b')


def short_location(location):
    """'kordoc 4.24.47 · 섹션 1 (쪽 근사) · 블록 3' -> '섹션 1 (쪽 근사) · 블록 3'."""
    location = re.sub(r'^kordoc [\d.]+ · ', '', location or '')
    return location.replace('기본 추출(대체 처리) · ', '')


def source_label(evidence):
    return f'{Path(evidence.filename).name} · {short_location(evidence.location)}'


def readable_sources(text, evidences):
    """People read file names, not IDs: replace evidence IDs with '파일 · 위치' and keep the IDs
    only in a final cross-reference table, so the app (and audits) can still trace every item."""
    by_id = {e.id: e for e in evidences}
    used = [i for i in dict.fromkeys(EVIDENCE_ID.findall(text)) if i in by_id]
    if not used:
        return text
    def label(match):
        evidence = by_id.get(match.group(0))
        return source_label(evidence) if evidence else match.group(0)
    text = re.sub(r'\*{0,2}\[근거:\s*(E-[A-Za-z0-9_-]+)\]\*{0,2}',
                  lambda m: f'(출처: {source_label(by_id[m.group(1)])})' if m.group(1) in by_id else m.group(0), text)
    out = []
    for line in text.splitlines():
        if line.startswith('|') and not line.startswith('|---'):
            line = EVIDENCE_ID.sub(label, line).replace('| 근거 |', '| 출처 |')
        out.append(line)
    out += ['', '## 6. 출처 번호 대조표', '',
            '해빈살려에서 원문을 바로 찾을 때 쓰는 번호입니다.', '']
    out += _table(['출처', '번호'], [(source_label(by_id[i]), i) for i in used])
    return '\n'.join(out) + '\n'


def pii_summary(evidences, report=''):
    """Kinds of personal information present in the sources or the draft."""
    from engine import Evidence
    found = personal_info_findings(list(evidences) + [Evidence('report', '', '', report or '', '')])
    return {kind: len(ids) for kind, ids in found.items()}


# ---------------------------------------------------------------- DOCX

def _docx_inline(paragraph, text):
    for part in re.split(r'(\*\*[^*]+\*\*)', text):
        if part.startswith('**') and part.endswith('**'):
            paragraph.add_run(part[2:-2]).bold = True
        elif part:
            paragraph.add_run(part)


WIDE_COLUMNS = ('내용', '역할', '파일')


def _docx_grid(table, header):
    """Explicit borders and widths so every Word-compatible viewer shows a real form."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        element = OxmlElement(f'w:{edge}')
        element.set(qn('w:val'), 'single'); element.set(qn('w:sz'), '4'); element.set(qn('w:color'), '7F8C9D')
        borders.append(element)
    table._tbl.tblPr.append(borders)
    total = 16.5
    wide = [i for i, name in enumerate(header) if name in WIDE_COLUMNS] or [len(header) - 1]
    narrow = 2.6 if len(header) > 2 else 3.2
    wide_width = (total - narrow * (len(header) - len(wide))) / len(wide)
    table.autofit = False
    widths = [Cm(wide_width if i in wide else narrow) for i in range(len(header))]
    for column, width in zip(table.columns, widths):
        column.width = width                       # w:gridCol
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = width                     # w:tcW
    layout = OxmlElement('w:tblLayout'); layout.set(qn('w:type'), 'fixed')
    table._tbl.tblPr.append(layout)
    table_width = OxmlElement('w:tblW'); table_width.set(qn('w:w'), str(int(total * 567))); table_width.set(qn('w:type'), 'dxa')
    for old in table._tbl.tblPr.findall(qn('w:tblW')):
        table._tbl.tblPr.remove(old)
    table._tbl.tblPr.append(table_width)
    for cell in table.rows[0].cells:
        shading = OxmlElement('w:shd')
        shading.set(qn('w:val'), 'clear'); shading.set(qn('w:fill'), 'E8EEF6')
        cell._tc.get_or_add_tcPr().append(shading)


def to_docx(markdown):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt
    document = Document()
    style = document.styles['Normal']
    style.font.name = '맑은 고딕'
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '맑은 고딕')
    style.font.size = Pt(10.5)
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith('|') and index + 1 < len(lines) and re.match(r'^\|(-+\|)+$', lines[index + 1].replace(' ', '')):
            header = [c.strip() for c in line.strip('|').split('|')]
            body = []
            index += 2
            while index < len(lines) and lines[index].startswith('|'):
                body.append([c.strip() for c in lines[index].strip('|').split('|')])
                index += 1
            table = document.add_table(rows=1 + len(body), cols=len(header))
            table.style = 'Table Grid'
            for c, value in enumerate(header):
                cell = table.rows[0].cells[c]
                cell.text = ''
                cell.paragraphs[0].add_run(value).bold = True
            for r, row in enumerate(body, 1):
                for c, value in enumerate(row[:len(header)]):
                    _docx_inline(table.rows[r].cells[c].paragraphs[0], value)
            _docx_grid(table, header)
            document.add_paragraph()
            continue
        if line.startswith('# '):
            heading = document.add_heading(line[2:], level=0)
            heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith('### '):
            document.add_heading(line[4:], level=3)
        elif line.startswith('## '):
            document.add_heading(line[3:], level=2)
        elif line.startswith('> '):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Pt(12)
            _docx_inline(paragraph, line[2:])
        elif re.match(r'^\s*- \[[ x]\] ', line):
            _docx_inline(document.add_paragraph(style='List Bullet'), line.split('] ', 1)[1])
        elif line.lstrip().startswith('- '):
            _docx_inline(document.add_paragraph(style='List Bullet'), line.lstrip()[2:])
        elif line.strip():
            _docx_inline(document.add_paragraph(), line)
        index += 1
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


# ---------------------------------------------------------------- HWPX

def hwpx_status():
    """(available, reason). Uses the bundled kordoc regardless of the reading mode."""
    from kordoc_reader import _configuration
    try:
        config = _configuration('auto')
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return False, f'HWPX 작성 자원을 사용할 수 없습니다: {exc}'
    if config is None:
        return False, 'HWPX 작성 자원(kordoc)이 이 배포본에 없습니다. DOCX 또는 Markdown으로 내려받아 주세요.'
    return True, ''


HWPX_OPTIONS = {'gongmun': {'preset': 'report', 'bodyFont': 'myeongjo', 'cover': False, 'toc': False},
                'page': {'footer': '해빈살려 · 인계자 검토 후 활용'}}


def hwpx_options(settings=None):
    """Agency form (기관 서식 견본) when registered, else the official report style with the
    agency's footer. kordoc does not combine a template with gongmun/page options."""
    import org_settings
    settings = settings or org_settings.load()
    if org_settings.has_template():
        return {'templatePath': str(org_settings.template_path())}
    options = json.loads(json.dumps(HWPX_OPTIONS))
    options['page']['footer'] = settings.get('footer') or HWPX_OPTIONS['page']['footer']
    return options


TEXT_ENTRIES = ('.xml', '.hpf', '.txt')
IMAGE_ENTRIES = ('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.emf', '.wmf', '.tif', '.tiff')


def hwpx_personal_info(data):
    """[(entry, kind)] of personal information left anywhere in the text parts of an HWPX."""
    from handover_brief import PII
    found = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.lower().endswith(TEXT_ENTRIES):
                text = archive.read(name).decode('utf-8', 'ignore')
                found += [(name, kind) for kind, pattern in PII.items() if pattern.search(text)]
    return found


def mask_hwpx(data):
    """Mask personal information in the FINAL HWPX — including header/footer text that comes from
    the agency form or settings, not only the manuscript. Only XML text nodes and preview text are
    changed (attributes untouched); every XML part must still parse. Returns (bytes, notes)."""
    from defusedxml import ElementTree
    notes = []
    source = zipfile.ZipFile(io.BytesIO(data))
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as target:
        for info in source.infolist():
            raw = source.read(info.filename)
            lower = info.filename.lower()
            if lower.endswith(('.xml', '.hpf')):
                text = raw.decode('utf-8')
                text = re.sub(r'>([^<]+)<', lambda m: '>' + mask(m.group(1)) + '<', text)
                ElementTree.fromstring(text.encode('utf-8'))       # still well-formed
                raw = text.encode('utf-8')
            elif lower.endswith('.txt'):
                raw = mask(raw.decode('utf-8', 'ignore')).encode('utf-8')
            elif lower.endswith(IMAGE_ENTRIES):
                notes.append(info.filename)
            compression = zipfile.ZIP_STORED if info.filename == 'mimetype' else zipfile.ZIP_DEFLATED
            target.writestr(info, raw, compress_type=compression)
    result = output.getvalue()
    left = hwpx_personal_info(result)
    if left:
        raise ValueError('HWPX에 개인정보가 남아 있어 내보내지 않았습니다: ' + ', '.join(sorted({k for _, k in left})))
    warnings = [f'이미지 {len(notes)}개(서식 견본의 로고·그림 등)는 글자를 검사·가림할 수 없습니다. 열어서 확인해 주세요.'] if notes else []
    return result, warnings


def to_hwpx(markdown, options=None, mask_pii=False):
    """Return (bytes, warnings). Raises ValueError with a user-facing message."""
    from kordoc_reader import _configuration
    config = _configuration('auto')
    if config is None:
        raise ValueError(hwpx_status()[1])
    node, package = config
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    bridge = root / 'app' / 'kordoc_writer.mjs'
    env = os.environ.copy()
    env['KORDOC_OFFLINE'] = '1'
    with tempfile.TemporaryDirectory(prefix='workbaton-hwpx-') as folder:
        request, output = Path(folder) / 'request.json', Path(folder) / 'output.hwpx'
        request.write_text(json.dumps({'markdown': markdown, 'options': options or HWPX_OPTIONS},
                                      ensure_ascii=False), encoding='utf-8')
        try:
            done = subprocess.run([str(Path(node).resolve()), '--max-old-space-size=1024', str(bridge),
                                   str((Path(package) / 'dist/index.js').resolve()), str(request), str(output)],
                                  capture_output=True, env=env, timeout=WRITER_TIMEOUT,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise ValueError('HWPX 작성이 60초 한도를 넘었습니다. DOCX로 내려받아 주세요.') from None
        except OSError:
            raise ValueError('HWPX 작성 엔진을 실행하지 못했습니다. DOCX로 내려받아 주세요.') from None
        try:
            result = json.loads(done.stdout.decode('utf-8') or '{}')
        except ValueError:
            result = {}
        if done.returncode or not result.get('success') or not output.is_file():
            raise ValueError('HWPX 작성에 실패했습니다. DOCX로 내려받아 주세요.')
        if not result.get('valid'):
            raise ValueError('작성한 HWPX가 구조 검사를 통과하지 못했습니다. DOCX로 내려받아 주세요.')
        data, warnings = output.read_bytes(), result.get('warnings') or []
        if mask_pii:
            data, extra = mask_hwpx(data)
            warnings = warnings + extra
        return data, warnings
