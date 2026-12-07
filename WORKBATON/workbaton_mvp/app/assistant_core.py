"""Local-first assistant workflows. No external transmission, no unsupervised sending."""
from __future__ import annotations
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, date
from pathlib import Path
from docx import Document
import io

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / '.runtime' / 'bridge.sqlite3'

def connect(db=None):
    path = Path(db or os.getenv('BRIDGE_DB_PATH', str(DEFAULT_DB)))
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript('''
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS handover (
      id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL,
      evidence_json TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
      saved_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS knowledge (
      id TEXT PRIMARY KEY, filename TEXT NOT NULL, location TEXT NOT NULL,
      body TEXT NOT NULL, category TEXT, loaded_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS tasks (
      id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, details TEXT NOT NULL,
      due_date TEXT NOT NULL, recurrence TEXT NOT NULL DEFAULT 'none',
      evidence_id TEXT, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS inbox (
      id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL, scheduled_for TEXT NOT NULL,
      kind TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL,
      UNIQUE(task_id,scheduled_for,kind));
    CREATE TABLE IF NOT EXISTS reports (
      id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL, for_date TEXT NOT NULL,
      title TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
      created_at TEXT NOT NULL, UNIQUE(task_id, for_date));
    CREATE TABLE IF NOT EXISTS guide_notes (
      id INTEGER PRIMARY KEY AUTOINCREMENT, context_key TEXT NOT NULL,
      question_id TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
      author TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS guide_notes_context ON guide_notes(context_key, question_id, id);
    CREATE TABLE IF NOT EXISTS approvals (
      id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NOT NULL, reviewer TEXT NOT NULL,
      action TEXT NOT NULL, timestamp TEXT NOT NULL);
    ''')
    if 'scope_json' not in {row['name'] for row in con.execute('PRAGMA table_info(handover)')}:
        con.execute('ALTER TABLE handover ADD COLUMN scope_json TEXT')
        con.commit()
    return con

def now(): return datetime.now().isoformat(timespec='seconds')

def save_knowledge(evidences, db=None):
    con=connect(db)
    with con:
        for e in evidences:
            con.execute('INSERT OR REPLACE INTO knowledge VALUES(?,?,?,?,?,?)',
                (e.id, e.filename, e.location, e.text, e.category, now()))
    count=con.execute('SELECT count(*) FROM knowledge').fetchone()[0]
    con.close()
    return count

def load_knowledge(db=None):
    from engine import Evidence
    con=connect(db)
    result=[Evidence(r['id'],r['filename'],r['location'],r['body'],r['category'])
            for r in con.execute('SELECT * FROM knowledge ORDER BY filename,location')]
    con.close()
    return result

def save_handover(body, evidences, approved=False, db=None, scope_review=None):
    from engine import evidences_json
    from handover_scope import valid_review
    evidences = list(evidences)
    if scope_review is not None and not valid_review(evidences, scope_review):
        raise ValueError('자료 선별 결과와 원문 근거가 일치하지 않습니다.')
    con = connect(db)
    try:
        with con:
            con.execute('INSERT OR REPLACE INTO handover(id,body,evidence_json,approved,saved_at,scope_json) VALUES(1,?,?,?,?,?)',
                        (body, evidences_json(evidences), int(approved), now(),
                         json.dumps(scope_review, ensure_ascii=False) if scope_review is not None else None))
    finally:
        con.close()


def load_handover(db=None):
    from engine import Evidence
    con = connect(db)
    try:
        row = con.execute('SELECT * FROM handover WHERE id=1').fetchone()
        if row is None:
            return None
        return {'report': row['body'], 'evidences': [Evidence(**item) for item in json.loads(row['evidence_json'])],
                'approved': bool(row['approved']),
                'scope_review': json.loads(row['scope_json']) if row['scope_json'] else None}
    finally:
        con.close()


def add_task(title, details, due_date, recurrence='none', evidence_id=None, db=None):
    if recurrence not in ('none','yearly','monthly'):raise ValueError('지원하지 않는 반복주기')
    date.fromisoformat(str(due_date))
    if not title.strip():raise ValueError('업무명 필요')
    con=connect(db)
    with con:
        cur=con.execute('INSERT INTO tasks(title,details,due_date,recurrence,evidence_id,created_at) VALUES(?,?,?,?,?,?)',
                    (title.strip(),details.strip(),str(due_date),recurrence,evidence_id,now()))
        task_id=cur.lastrowid
    con.close()
    return task_id

def list_tasks(db=None):
    con=connect(db)
    rows=[dict(r) for r in con.execute("SELECT * FROM tasks ORDER BY due_date, id")]
    con.close();return rows

def set_task_status(task_id, status, db=None):
    if status not in ('pending','done','cancelled'):raise ValueError('잘못된 상태')
    con=connect(db)
    with con:con.execute('UPDATE tasks SET status=? WHERE id=?',(status,task_id))
    con.close()

def date_for_year(original, year):
    d=date.fromisoformat(original)
    try:return d.replace(year=year)
    except ValueError:return d.replace(year=year,day=28)

def next_occurrences(task, today=None):
    """Return near due dates for tasks, including current recurrence; ±45 day window."""
    today=today or date.today()
    base=date.fromisoformat(task['due_date'])
    if task['recurrence']=='none':return [base]
    if task['recurrence']=='yearly':return [date_for_year(task['due_date'],y) for y in (today.year-1,today.year,today.year+1) if y>=base.year]
    result=[]
    for year in (today.year-1,today.year,today.year+1):
        for month in range(1,13):
            if (year,month)<(base.year,base.month):continue
            import calendar
            d=date(year,month,min(base.day,calendar.monthrange(year,month)[1]))
            if abs((d-today).days)<=45:result.append(d)
    return result

def source_context(con, task, limit=5):
    # Bound to a cited source when available. No invented numeric facts.
    rows=[]
    if task['evidence_id']:
        rows=con.execute('SELECT * FROM knowledge WHERE id=?',(task['evidence_id'],)).fetchall()
    if not rows:
        words=re.findall(r'[가-힣a-zA-Z0-9]{2,}',task['title']+' '+task['details'])[:8]
        candidates=con.execute('SELECT * FROM knowledge LIMIT 4000').fetchall()
        ranked=sorted(candidates,key=lambda r:sum(w.lower() in r['body'].lower() for w in words),reverse=True)
        rows=[r for r in ranked if any(w.lower() in r['body'].lower() for w in words)][:limit]
    return rows[:limit]

def compose_report(con,task,due):
    src=source_context(con,task)
    lines=[f'# {task["title"]} — 업무보고 초안', '', f'- 기준일: {due.isoformat()}',
           '- 상태: **AI/규칙 기반 자동 작성 · 담당자 검토 전**',
           '- 안내: 원본 자료에서 확인하지 못한 실적·수치는 임의로 생성하지 않습니다.', '',
           '## 1. 작성 목적', task['details'] or '담당자 작성 필요', '',
           '## 2. 과거 업무자료에서 확인한 내용']
    if src:
        for r in src:
            lines.append(f'- {r["body"][:350]}  (출처: {r["filename"]} · {r["location"]})')
    else:lines.append('- 확인 가능한 참고자료 없음. 관련 자료 등록 필요')
    lines.extend(['','## 3. 이번 회차 실적·변동 사항','- [담당자 작성] 실제 처리 실적 및 관련 수치',
                  '- [담당자 작성] 이전 회차와 달라진 사항','','## 4. 미결 사항 및 다음 조치',
                  '- [담당자 작성] 검토 사항, 책임자, 마감일','','## 5. 검토·승인',
                  '- 작성자: [입력]','- 검토자: [입력]','- 승인 상태: 미승인'])
    return '\n'.join(lines)

def run_due(today=None, db=None, notify_days=7):
    """Idempotent scheduled pass; creates local inbox and draft, never emails or approves."""
    today=today or date.today()
    con=connect(db);alerts=0;reports=0
    with con:
        for task in [dict(x) for x in con.execute("SELECT * FROM tasks WHERE status='pending'")]:
            for due in next_occurrences(task,today):
                gap=(due-today).days
                if 0<=gap<=notify_days:
                    c=con.execute('INSERT OR IGNORE INTO inbox(task_id,scheduled_for,kind,body,created_at) VALUES(?,?,?,?,?)',
                       (task['id'],due.isoformat(),'reminder',f'{task["title"]}: {gap}일 후 마감 ({due.isoformat()})',now()))
                    alerts+=c.rowcount
                if gap==0:
                    body=compose_report(con,task,due)
                    c=con.execute('INSERT OR IGNORE INTO reports(task_id,for_date,title,body,created_at) VALUES(?,?,?,?,?)',
                       (task['id'],due.isoformat(),f'{task["title"]} — {due.isoformat()}',body,now()))
                    reports+=c.rowcount
    con.close()
    return {'new_reminders':alerts,'new_drafts':reports,'run_date':today.isoformat()}

def list_inbox(db=None):
    con=connect(db)
    rows=[dict(r) for r in con.execute('SELECT * FROM inbox ORDER BY scheduled_for DESC,id DESC')]
    con.close();return rows

def list_reports(db=None):
    con=connect(db)
    rows=[dict(r) for r in con.execute('SELECT * FROM reports ORDER BY for_date DESC,id DESC')]
    con.close();return rows

def update_report(report_id, text, db=None):
    con=connect(db)
    with con:con.execute("UPDATE reports SET body=?,status='draft' WHERE id=?",(text,report_id))
    con.close()

def approve_report(report_id, reviewer, db=None):
    if not reviewer.strip():raise ValueError('검토자 이름 필요')
    con=connect(db)
    with con:
        con.execute("UPDATE reports SET status='approved' WHERE id=?",(report_id,))
        con.execute('INSERT INTO approvals(report_id,reviewer,action,timestamp) VALUES(?,?,?,?)',
                    (report_id,reviewer.strip(),'approve',now()))
    con.close()

def extract_candidate_tasks(evidences, reference_date=None, reference_year=None, month=None):
    """Date proposals only. Inferred dates and invalid occurrences remain visible."""
    from date_candidates import parse_date_candidates
    out=[];seen=set()
    for ev in evidences:
        for item in parse_date_candidates(ev.text, reference_date, reference_year):
            if month is not None and item['month'] != month:
                continue
            key=(ev.id,item['due_date'],item['recurrence'],item['original'])
            if key in seen:
                continue
            seen.add(key)
            title=ev.text[:68]+('…' if len(ev.text)>68 else '')
            out.append(dict(title=title,details=ev.text[:600],due_date=item['due_date'],
                            recurrence=item['recurrence'],evidence_id=ev.id,date_basis=item['basis'],
                            year_inferred=item['year_inferred'],month_inferred=item['month_inferred'],
                            calendar_month=item['month']))
    return out[:80]


def export_report_docx(text):
    document=Document()
    for line in text.splitlines():
        if line.startswith('## '):document.add_heading(line[3:],2)
        elif line.startswith('# '):document.add_heading(line[2:],1)
        elif line.startswith('- '):document.add_paragraph(line[2:],style='List Bullet')
        elif line.strip():document.add_paragraph(line)
    output=io.BytesIO();document.save(output);return output.getvalue()


def save_guide_note(context_key, question_id, question, answer, author, db=None):
    """Explicit manual input, kept separately from documentary evidence. Append revisions."""
    if not all(isinstance(value, str) and value.strip() for value in
               (context_key, question_id, question, answer, author)):
        raise ValueError('질문·보충 설명·입력자 이름을 입력해 주세요.')
    if len(answer) > 12000 or len(author) > 100:
        raise ValueError('보충 설명은 12,000자, 입력자 이름은 100자 이내로 작성해 주세요.')
    con = connect(db)
    try:
        with con:
            con.execute('INSERT INTO guide_notes(context_key,question_id,question,answer,author,updated_at) VALUES(?,?,?,?,?,?)',
                        (context_key, question_id, question, answer.strip(), author.strip(), now()))
    finally:
        con.close()


def list_guide_notes(context_key, db=None, history=False):
    con = connect(db)
    try:
        sql = 'SELECT n.* FROM guide_notes n WHERE n.context_key=?'
        if not history:
            sql += ' AND NOT EXISTS (SELECT 1 FROM guide_notes newer WHERE newer.context_key=n.context_key AND newer.question_id=n.question_id AND newer.id>n.id)'
        return [dict(row) for row in con.execute(sql + ' ORDER BY n.id', (context_key,))]
    finally:
        con.close()
