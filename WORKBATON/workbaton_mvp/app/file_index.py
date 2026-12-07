"""Read-only, opt-in local folder indexing. FTS5 search never calls an AI/API.
Metadata and supported document text are indexed separately; originals are never changed.
"""
from __future__ import annotations
from dataclasses import asdict
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata
import uuid
import zipfile

from engine import Evidence, SUPPORTED, extract

MAX_FILE_BYTES = 15_000_000
MAX_BODY_CHARS = 200_000
MAX_FILES = 50_000
EXCLUDED_DIRS = {'.git', '.runtime', '.venv', 'venv', '__pycache__', 'node_modules',
                 '$RECYCLE.BIN', 'System Volume Information'}
TEXT_EXTENSIONS = {'.csv','.log','.json','.jsonl','.xml','.html','.htm','.css','.js','.ts','.py','.sql','.yaml','.yml','.ini','.toml','.rst','.ps1','.bat'}
CONTENT_EXTENSIONS = SUPPORTED | TEXT_EXTENSIONS
PROGRAM_ROOT = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]


def normalize(text):
    return unicodedata.normalize('NFC', str(text))


def searchable_text(text):
    text=normalize(text).replace('\u200b','').replace('\ufeff','').replace('\u00ad','')
    return re.sub(r'\s+',' ',text).strip()


def database_path():
    configured = os.getenv('BRIDGE_INDEX_DB_PATH')
    if configured:
        return Path(configured)
    main_db = Path(os.getenv('BRIDGE_DB_PATH', str(PROGRAM_ROOT / '.runtime/bridge.sqlite3')))
    return main_db.with_name('file_index.sqlite3')


def connect_index(db=None):
    path = Path(db or database_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript('''
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS pc_index_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pc_roots (
          path TEXT PRIMARY KEY, scanned_at TEXT, complete INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS pc_files (
          id INTEGER PRIMARY KEY, root TEXT NOT NULL REFERENCES pc_roots(path),
          path TEXT NOT NULL UNIQUE, name TEXT NOT NULL, relative_path TEXT NOT NULL,
          suffix TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
          body TEXT NOT NULL DEFAULT '', evidence_json TEXT NOT NULL DEFAULT '[]',
          sha256 TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '', truncated INTEGER NOT NULL DEFAULT 0,
          seen_token TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS pc_files_root_status ON pc_files(root,status);
        CREATE VIRTUAL TABLE IF NOT EXISTS pc_file_fts USING fts5(
          name, relative_path, body, content='pc_files', content_rowid='id', tokenize='trigram');
        CREATE TRIGGER IF NOT EXISTS pc_files_ai AFTER INSERT ON pc_files BEGIN
          INSERT INTO pc_file_fts(rowid,name,relative_path,body)
          VALUES(new.id,new.name,new.relative_path,new.body);
        END;
        CREATE TRIGGER IF NOT EXISTS pc_files_ad AFTER DELETE ON pc_files BEGIN
          INSERT INTO pc_file_fts(pc_file_fts,rowid,name,relative_path,body)
          VALUES('delete',old.id,old.name,old.relative_path,old.body);
        END;
        CREATE TRIGGER IF NOT EXISTS pc_files_au AFTER UPDATE OF name,relative_path,body ON pc_files BEGIN
          INSERT INTO pc_file_fts(pc_file_fts,rowid,name,relative_path,body)
          VALUES('delete',old.id,old.name,old.relative_path,old.body);
          INSERT INTO pc_file_fts(rowid,name,relative_path,body)
          VALUES(new.id,new.name,new.relative_path,new.body);
        END;
        ''')
        version=con.execute("SELECT value FROM pc_index_meta WHERE key='search_version'").fetchone()
        if version is None or version['value']!='3':
            # Migrate cached text only; never open originals as a side effect of opening the UI.
            with con:
                for row in con.execute("SELECT id,body FROM pc_files WHERE body<>''").fetchall():
                    body=searchable_text(row['body'])
                    if body!=row['body']:con.execute('UPDATE pc_files SET body=? WHERE id=?',(body,row['id']))
                placeholders=','.join('?' for _ in CONTENT_EXTENSIONS)
                con.execute(f"UPDATE pc_files SET status='pending',detail='' WHERE status='name_only' AND size<=? AND suffix IN ({placeholders})",(MAX_FILE_BYTES,*sorted(CONTENT_EXTENSIONS)))
                con.execute("INSERT OR REPLACE INTO pc_index_meta VALUES('search_version','3')")
    except sqlite3.Error:
        con.close()
        raise ValueError('파일 검색 DB를 준비하지 못했습니다. FTS5 trigram을 지원하는 SQLite가 포함된 배포본과 데이터 폴더 권한을 확인하세요.') from None
    return con


def validate_root(raw):
    if not str(raw).strip():
        raise ValueError('검색할 폴더 경로를 입력하세요.')
    candidate = Path(raw).expanduser()
    if any(p.is_symlink() for p in (candidate, *candidate.parents)):
        raise ValueError('바로가기·심볼릭 링크 대신 실제 폴더를 지정하세요.')
    root = candidate.resolve(strict=True)
    if not root.is_dir() or root == Path(root.anchor) or root == PROGRAM_ROOT:
        raise ValueError('드라이브 전체나 앱 폴더 대신 바탕화면·문서 등 자료 폴더를 지정하세요.')
    return root


def scan_folder(raw, db=None, max_files=MAX_FILES, on_progress=None):
    """Fast metadata scan. Unchanged documents are not opened or re-extracted."""
    root = validate_root(raw)
    if not 1 <= max_files <= MAX_FILES:
        raise ValueError('한 번에 최대 50,000개 파일을 등록할 수 있습니다.')
    con = connect_index(db)
    scan_token = uuid.uuid4().hex
    result = {'scanned':0, 'new':0, 'changed':0, 'unchanged':0, 'removed':0,
              'complete':True, 'errors':[]}
    try:
        for previous in con.execute('SELECT path FROM pc_roots'):
            other = Path(previous['path'])
            if other != root and (root.is_relative_to(other) or other.is_relative_to(root)):
                raise ValueError('이미 등록한 상위·하위 폴더와 겹칩니다. 기존 폴더에서 새 파일 반영을 실행하세요.')
        with con:
            con.execute('INSERT OR IGNORE INTO pc_roots(path) VALUES(?)', (str(root),))
            def record_error(error):
                result['complete'] = False
                if len(result['errors']) < 20:
                    result['errors'].append(str(error))
            for directory, subdirs, filenames in os.walk(root, followlinks=False, onerror=record_error):
                subdirs[:] = sorted(d for d in subdirs if not d.startswith('.') and d not in EXCLUDED_DIRS
                    and not (Path(directory)/d).is_symlink() and (Path(directory)/d).resolve() != PROGRAM_ROOT)
                for name in sorted(filenames):
                    path = Path(directory)/name
                    if name.startswith('.') or path.is_symlink() or path.suffix.lower() in ('.sqlite3','.db') or name.endswith(('-wal','-shm')):
                        continue
                    if result['scanned'] >= max_files:
                        result['complete'] = False
                        break
                    try:
                        info = path.stat()
                        if not path.is_file() or not path.resolve().is_relative_to(root):
                            continue
                        old = con.execute('SELECT size,mtime_ns FROM pc_files WHERE path=?', (str(path),)).fetchone()
                        suffix = path.suffix.lower()
                        status = 'pending' if suffix in CONTENT_EXTENSIONS and info.st_size <= MAX_FILE_BYTES else 'name_only'
                        detail = '15MB 초과 · 파일명만 검색' if suffix in CONTENT_EXTENSIONS and info.st_size > MAX_FILE_BYTES else ''
                        if old is None:
                            con.execute('''INSERT INTO pc_files(root,path,name,relative_path,suffix,size,mtime_ns,status,detail,seen_token)
                                VALUES(?,?,?,?,?,?,?,?,?,?)''', (str(root),str(path),normalize(name),normalize(path.relative_to(root).as_posix()),
                                suffix,info.st_size,info.st_mtime_ns,status,detail,scan_token))
                            result['new'] += 1
                        elif old['size'] != info.st_size or old['mtime_ns'] != info.st_mtime_ns:
                            con.execute('''UPDATE pc_files SET size=?,mtime_ns=?,body='',evidence_json='[]',sha256='',
                                status=?,detail=?,truncated=0,seen_token=? WHERE path=?''',
                                (info.st_size,info.st_mtime_ns,status,detail,scan_token,str(path)))
                            result['changed'] += 1
                        else:
                            con.execute('UPDATE pc_files SET seen_token=? WHERE path=?', (scan_token,str(path)))
                            result['unchanged'] += 1
                        result['scanned'] += 1
                        if on_progress and result['scanned'] % 250 == 0:
                            on_progress(result['scanned'])
                    except OSError as exc:
                        record_error(f'{path}: {type(exc).__name__}')
                if not result['complete'] and result['scanned'] >= max_files:
                    break
            if result['complete']:
                result['removed'] = con.execute('DELETE FROM pc_files WHERE root=? AND seen_token<>?', (str(root),scan_token)).rowcount
            con.execute('UPDATE pc_roots SET scanned_at=?,complete=? WHERE path=?',
                        (datetime.now().isoformat(timespec='seconds'),int(result['complete']),str(root)))
        return result
    finally:
        con.close()


def _current_path(row):
    path = Path(row['path'])
    if path.is_symlink() or any(p.is_symlink() for p in path.parents) or not path.resolve().is_relative_to(Path(row['root'])):
        raise ValueError('파일 위치가 바뀌었습니다. 새 파일 반영을 실행하세요.')
    info = path.stat()
    if (info.st_size, info.st_mtime_ns) != (row['size'], row['mtime_ns']):
        raise ValueError('파일이 변경되었습니다. 새 파일 반영과 본문 색인을 다시 실행하세요.')
    return path


def _extract_document(path, data, include_ocr=False):
    if path.suffix.lower() == '.pdf' and include_ocr:
        import pymupdf
        truncated=False
        with pymupdf.open(stream=data,filetype='pdf') as original:
            if len(original)>200:
                with pymupdf.open() as subset:
                    subset.insert_pdf(original,from_page=0,to_page=199)
                    data=subset.tobytes()
                truncated=True
        evidences,logs=extract([(str(path),data)])
        if any(line.startswith('오류:') for line in logs):raise ValueError(logs[0][:250])
        return evidences,truncated
    if path.suffix.lower() == '.pdf':
        import pymupdf
        evidences = []
        with pymupdf.open(stream=data, filetype='pdf') as document:
            if document.needs_pass:
                raise ValueError('암호 PDF · 파일명만 검색 가능')
            pages = min(len(document), 200)
            for i in range(pages):
                text = document[i].get_text().strip()
                if text:
                    for offset in range(0, len(text), 1100):
                        content = normalize(text[offset:offset+1100])
                        ident = hashlib.sha256(f'{path}\0{i}\0{offset}\0{content}'.encode()).hexdigest()[:12]
                        evidences.append(Evidence('E-'+ident,str(path),f'{i+1}쪽',content,'기타'))
                if sum(len(e.text) for e in evidences) >= MAX_BODY_CHARS:
                    return evidences, True
            return evidences, len(document) > pages
    if path.suffix.lower() in TEXT_EXTENSIONS:
        text = ''
        encodings=('utf-16',) if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','cp949')
        for encoding in encodings:
            try:
                text=data.decode(encoding); break
            except UnicodeDecodeError:
                continue
        if not text or '\x00' in text:
            raise ValueError('텍스트 인코딩을 읽을 수 없거나 바이너리 파일입니다.')
        ident = hashlib.sha256(str(path).encode()+data).hexdigest()[:12]
        return [Evidence('E-'+ident,str(path),'텍스트 본문',normalize(text[:MAX_BODY_CHARS]),'기타')], len(text)>MAX_BODY_CHARS
    if path.suffix.lower() in ('.docx','.xlsx','.hwpx','.pptx'):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(m.file_size for m in archive.infolist()) > 150_000_000:
                raise ValueError('문서 내부 크기가 본문 색인 한도를 초과했습니다.')
    evidences, logs = extract([(str(path),data)])
    if any(line.startswith('오류:') for line in logs):
        raise ValueError(logs[0][:250])
    return evidences, False


def index_contents(raw, db=None, batch_size=25, on_progress=None, include_ocr=False):
    root = validate_root(raw)
    con = connect_index(db)
    result = {'indexed':0, 'no_text':0, 'errors':[]}
    try:
        rows = con.execute('SELECT * FROM pc_files WHERE root=? AND status=? ORDER BY id LIMIT ?',
                           (str(root),'pending',min(max(batch_size,1),100))).fetchall()
        for number, row in enumerate(rows,1):
            try:
                path = _current_path(row)
                data = path.read_bytes()
                _current_path(row)
                evidences, truncated = _extract_document(path,data,include_ocr=include_ocr)
                kept=[]; used=0
                for e in evidences:
                    text = normalize(e.text)[:max(MAX_BODY_CHARS-used,0)]
                    if not text:
                        truncated=True;break
                    if len(text) < len(normalize(e.text)):
                        truncated=True
                    kept.append(Evidence(e.id,e.filename,e.location,text,e.category));used+=len(text)
                body=searchable_text(' '.join(e.text for e in kept))
                status='indexed' if body.strip() else 'no_text'
                detail='' if body.strip() else '본문 글자 없음 · 스캔 PDF는 인수인계 자료로 가져올 때 OCR 가능'
                with con:
                    con.execute('''UPDATE pc_files SET body=?,evidence_json=?,sha256=?,status=?,detail=?,truncated=? WHERE id=?''',
                        (body,json.dumps([asdict(e) for e in kept],ensure_ascii=False),hashlib.sha256(data).hexdigest(),status,detail,int(truncated),row['id']))
                result['indexed' if body.strip() else 'no_text']+=1
            except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as exc:
                message=str(exc)[:250]
                with con:
                    con.execute('UPDATE pc_files SET status=?,detail=? WHERE id=?',('error',message,row['id']))
                result['errors'].append(f'{row["name"]}: {message}')
            if on_progress:
                on_progress(number,len(rows))
        return result
    finally:
        con.close()


def list_roots(db=None):
    con=connect_index(db)
    try:
        return [dict(row) for row in con.execute('''SELECT r.path,r.scanned_at,r.complete,count(f.id) AS files,
          sum(CASE WHEN f.status='indexed' THEN 1 ELSE 0 END) AS indexed,
          sum(CASE WHEN f.status='pending' THEN 1 ELSE 0 END) AS pending,
          sum(CASE WHEN f.status='error' THEN 1 ELSE 0 END) AS errors,
          sum(CASE WHEN f.status='name_only' THEN 1 ELSE 0 END) AS name_only,
          sum(CASE WHEN f.status='no_text' THEN 1 ELSE 0 END) AS no_text
          FROM pc_roots r LEFT JOIN pc_files f ON f.root=r.path GROUP BY r.path ORDER BY r.path''')]
    finally:
        con.close()


def retry_errors(raw, db=None):
    root=validate_root(raw);con=connect_index(db)
    try:
        with con:
            return con.execute("UPDATE pc_files SET status='pending' WHERE root=? AND status='error'",(str(root),)).rowcount
    finally:
        con.close()


def search_files(query, db=None, names_only=False, root=None, suffix=None, limit=100, match_mode='all'):
    query=searchable_text(query)
    if match_mode not in ('all','any','phrase'):raise ValueError('검색 방식을 확인하세요.')
    terms=[query] if match_mode=='phrase' else re.findall(r'[^\W_]+',query,flags=re.UNICODE)
    terms=[term for term in terms if len(term)>=2]
    if not terms or len(query)>200 or any(len(term)<2 for term in terms):
        raise ValueError('검색어는 2글자 이상, 전체 200자 이내로 입력하세요. 여러 단어는 공백으로 구분합니다.')
    con=connect_index(db)
    try:
        clauses=[]; params=[]; score_params=[]
        if root:
            clauses.append('f.root=?');params.append(str(root))
        if suffix:
            clauses.append('f.suffix=?');params.append(suffix.lower())
        if all(len(term)>=3 for term in terms):
            expression=(' OR ' if match_mode=='any' else ' AND ').join('"'+term.replace('"','""')+'"' for term in terms)
            if names_only:
                expression='{name relative_path}: ('+expression+')'
            clauses.insert(0,'pc_file_fts MATCH ?'); params.insert(0,expression)
            source='pc_file_fts JOIN pc_files f ON f.id=pc_file_fts.rowid'
            excerpt="snippet(pc_file_fts,2,'','',' … ',24)"
            order='bm25(pc_file_fts,6,2,1),f.path'
        else:
            # FTS trigram cannot MATCH two-character terms; literal LIKE also handles Korean bigrams.
            columns=['f.name','f.relative_path']+([] if names_only else ['f.body'])
            term_clauses=[];score_parts=[];score_params=[]
            for term in terms:
                literal=term.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
                term_clause='('+' OR '.join(c+" LIKE ? ESCAPE '\\'" for c in columns)+')'
                term_clauses.append(term_clause)
                params.extend(['%'+literal+'%']*len(columns))
                # Relevance: files containing more of the terms first, a file-name hit counts extra.
                score_parts.append(f"(CASE WHEN {term_clause} THEN 2 ELSE 0 END)+(CASE WHEN f.name LIKE ? ESCAPE '\\' THEN 1 ELSE 0 END)")
                score_params.extend(['%'+literal+'%']*len(columns)+['%'+literal+'%'])
            clauses.append('('+(' OR ' if match_mode=='any' else ' AND ').join(term_clauses)+')')
            source='pc_files f';excerpt='substr(f.body,1,240)'
            order='('+'+'.join(score_parts)+') DESC,f.mtime_ns DESC,f.path'
        if source=='pc_files f':
            params.extend(score_params)
        params.append(min(max(limit,1),200))
        sql=f'''SELECT f.id,f.root,f.path,f.name,f.suffix,f.size,f.mtime_ns,f.status,f.detail,f.truncated,f.sha256,
                 {excerpt} AS excerpt FROM {source} WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT ?'''
        return [dict(row) for row in con.execute(sql,params)]
    finally:
        con.close()


VERSION_MARKS = re.compile(r'\(\s*\d+\s*\)|[\s_\-]*(?:최+종|수정본?|사본|복사본|copy|백업|backup|v\s*\d+(?:\.\d+)*|ver\s*\d+|rev\s*\d+|\d{6,8}|\d{4}[.\-]\d{1,2}[.\-]\d{1,2})', re.I)


def version_key(name):
    """Same document across copies/versions: '계획(최종).hwp', '계획_v2.hwpx', '계획 (1).hwp' -> '계획'."""
    stem = Path(name).stem
    base = VERSION_MARKS.sub(' ', stem)
    return re.sub(r'[\s_\-()\[\].]+', '', base).casefold() or stem.casefold()


def annotate_results(results):
    """Add modified date, identical-content count and version-sibling count to search rows.
    Long-used PCs keep many copies and versions of the same document; this makes them visible."""
    from collections import Counter
    from datetime import datetime
    same_content = Counter(r.get('sha256') for r in results if r.get('sha256'))
    versions = Counter(version_key(r['name']) for r in results)
    newest = {}
    for r in results:
        key = version_key(r['name'])
        newest[key] = max(newest.get(key, 0), r['mtime_ns'])
    for r in results:
        key = version_key(r['name'])
        r['modified'] = datetime.fromtimestamp(r['mtime_ns'] / 1e9).strftime('%Y-%m-%d')
        r['same_content'] = same_content.get(r.get('sha256'), 1) if r.get('sha256') else 1
        r['versions'] = versions[key]
        r['newest_version'] = r['mtime_ns'] == newest[key]
    return results


def indexed_evidences(file_ids, db=None):
    """Read only current cached excerpts, with a content hash check before AI use."""
    con=connect_index(db);result=[]
    try:
        for ident in dict.fromkeys(file_ids):
            row=con.execute('SELECT * FROM pc_files WHERE id=?',(ident,)).fetchone()
            if row is None:
                raise ValueError('검색 목록에서 사라진 파일입니다. 다시 검색하세요.')
            path=_current_path(row)
            if row['status'] != 'indexed':
                continue
            if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:
                raise ValueError('파일 내용이 색인 이후 달라졌습니다. 새 파일 반영과 본문 색인을 다시 실행하세요.')
            result.extend(Evidence(**e) for e in json.loads(row['evidence_json']))
        return result
    finally:
        con.close()


def files_for_handover(file_ids, db=None):
    """Re-read selected originals so handovers use full supported extraction, including OCR."""
    con=connect_index(db);files=[]
    try:
        for ident in dict.fromkeys(file_ids):
            row=con.execute('SELECT * FROM pc_files WHERE id=?',(ident,)).fetchone()
            if row is None:
                raise ValueError('파일 목록이 바뀌었습니다. 다시 검색하세요.')
            path=_current_path(row)
            if path.suffix.lower() not in SUPPORTED or row['size']>MAX_FILE_BYTES:
                raise ValueError(f'{row["name"]}: 인수인계 지원 형식·15MB 제한을 확인하세요.')
            files.append((str(path),path.read_bytes()))
        return files
    finally:
        con.close()


def forget_root(raw, db=None):
    """Remove only the selected root's rebuildable index, including missing/moved roots."""
    con=connect_index(db)
    try:
        with con:
            con.execute('DELETE FROM pc_files WHERE root=?',(str(raw),))
            con.execute('DELETE FROM pc_roots WHERE path=?',(str(raw),))
    finally:
        con.close()


def queue_pdf_ocr(raw,db=None):
    root=validate_root(raw);con=connect_index(db)
    try:
        with con:
            return con.execute("UPDATE pc_files SET status='pending' WHERE root=? AND suffix='.pdf' AND size<=?",(str(root),MAX_FILE_BYTES)).rowcount
    finally:con.close()
