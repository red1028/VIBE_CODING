"""Browser-selected folder ingestion. Uploaded original bytes never persisted."""
from __future__ import annotations
import hashlib
import re
from datetime import datetime
from pathlib import PurePosixPath
from engine import SUPPORTED, extract, content_fingerprint
from assistant_core import connect
from source_manager import MAX_FILE_BYTES, MAX_FILES, tables, drop_file_evidence, stored_intact

MAX_TOTAL_BYTES=150_000_000


def collect_uploads(items):
    """Individual files and ZIPs from '파일 선택 · 간편 시작' -> (files, excluded).

    Same limits as folder upload (per file, file count, total bytes). ZIP entries are checked by
    their declared size *before* reading, so an oversized archive is not loaded into memory.
    The same content given twice (alone and inside a ZIP) is read once; a different file with a
    name already used is kept under '<zip name>/<entry>'. excluded = [(name, reason)] for the screen."""
    import io
    import zipfile
    files=[];excluded=[];total=0;names=set();digests={}
    def accept(name,size,read):
        nonlocal total
        if _suffix(name) not in SUPPORTED:
            excluded.append((name,'지원하지 않는 파일 형식'));return
        if size>MAX_FILE_BYTES:
            excluded.append((name,f'파일 크기 제한 {MAX_FILE_BYTES//1_000_000}MB 초과'));return
        if len(files)>=MAX_FILES:
            excluded.append((name,f'파일 개수 제한 {MAX_FILES}개 초과'));return
        if total+size>MAX_TOTAL_BYTES:
            excluded.append((name,f'전체 처리 용량 제한 {MAX_TOTAL_BYTES//1_000_000}MB 초과'));return
        data=read()
        if len(data)>MAX_FILE_BYTES or total+len(data)>MAX_TOTAL_BYTES:  # a ZIP header may understate the size
            excluded.append((name,'압축을 풀어 보니 크기 제한 초과'));return
        digest=hashlib.sha256(data).hexdigest()
        if digest in digests:
            excluded.append((name,f'같은 내용의 파일을 이미 넣음: {digests[digest]}'));return
        digests[digest]=name;files.append((name,data));names.add(name);total+=len(data)
    for upload_name,data in items:
        if not upload_name.lower().endswith('.zip'):
            accept(upload_name,len(data),lambda data=data:data);continue
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for entry in archive.infolist():
                    if entry.is_dir():continue
                    name=entry.filename if entry.filename not in names else f'{upload_name}/{entry.filename}'
                    try:
                        accept(name,entry.file_size,lambda entry=entry:archive.read(entry))
                    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,OSError,ValueError) as exc:
                        excluded.append((name,f'압축 안의 파일을 읽지 못함 ({type(exc).__name__})'))
        except (zipfile.BadZipFile,OSError,ValueError) as exc:
            excluded.append((upload_name,f'압축 파일을 열지 못함 — 손상되었거나 ZIP이 아님 ({type(exc).__name__})'))
    return files,excluded


def _suffix(name):
    return PurePosixPath(str(name).replace('\\','/')).suffix.lower()


def validate_uploaded_files(files):
    if len(files)>MAX_FILES:raise ValueError(f'파일 개수 제한: {MAX_FILES}개')
    result=[];total=0;seen=set()
    for rawname,data in files:
        name=str(rawname).replace('\\','/')
        p=PurePosixPath(name)
        if not name or p.is_absolute() or any(x in ('','.','..') for x in name.split('/')) or ':' in name or '\x00' in name:
            raise ValueError(f'안전하지 않은 상대 경로: {name!r}')
        if p.suffix.lower() not in SUPPORTED:continue
        if len(data)>MAX_FILE_BYTES:raise ValueError(f'{name}: {MAX_FILE_BYTES//1_000_000}MB 제한 초과')
        if name in seen:raise ValueError(f'중복 파일명: {name}')
        seen.add(name);total+=len(data)
        if total>MAX_TOTAL_BYTES:raise ValueError('총 업로드 크기 제한: 150MB')
        result.append((name,data))
    return result

def _root(name):
    name=name.strip()
    if not name or len(name)>80 or re.search(r'[\x00-\x1f]',name):
        raise ValueError('자료 묶음 이름은 1~80자의 일반 텍스트로 입력하세요.')
    return 'browser-folder:'+name

def sync_local_upload(files,collection,db=None):
    root=_root(collection)
    files=validate_uploaded_files(files)
    if not files:raise ValueError('지원되는 문서가 없습니다.')
    con=connect(db);tables(con)
    prev={r['relative_path']:dict(r) for r in con.execute('SELECT * FROM source_files WHERE root=?',(root,))}
    changed=unchanged=count=0;errors=[];warnings=[]
    try:
        for rel,data in files:
            try:
                digest=content_fingerprint(rel, data)
            except Exception as exc:
                errors.append(f'오류: {rel} ({type(exc).__name__}: {exc})')
                continue
            if (rel in prev and prev[rel]['sha256']==digest and prev[rel]['status']=='ok'
                    and stored_intact(con,root,rel,prev[rel]['evidence_count'])):
                unchanged+=1;continue
            evidence,logs=extract([(f'{collection}/{rel}',data)],namespace=root)
            if any(x.startswith('오류:') for x in logs):
                errors.extend(logs);continue
            file_warnings=[line for line in logs if line.startswith('경고:')]
            warnings.extend(file_warnings)
            with con:
                drop_file_evidence(con,root,rel)
                now=datetime.now().isoformat(timespec='seconds')
                for e in evidence:
                    con.execute('INSERT OR REPLACE INTO knowledge VALUES(?,?,?,?,?,?)',(e.id,e.filename,e.location,e.text,e.category,now))
                    con.execute('INSERT INTO source_evidence VALUES(?,?,?)',(root,rel,e.id))
                con.execute('INSERT OR REPLACE INTO source_files VALUES(?,?,?,?,?,?,?)',
                    (root,rel,digest,len(data),now,'fallback' if file_warnings else 'ok',len(evidence)))
            changed+=1;count+=len(evidence)
        # Evidence of exactly the files chosen this time (new, changed or unchanged), so the
        # handover is built from this folder only — not from everything ever stored on this PC.
        chosen=[rel for rel,_ in files]
        evidence_ids=[r[0] for rel in chosen for r in con.execute(
            'SELECT evidence_id FROM source_evidence WHERE root=? AND relative_path=?',(root,rel))]
        return {'changed':changed,'unchanged':unchanged,'new_evidences':count,'errors':errors,'warnings':warnings,
                'evidence_ids':evidence_ids}
    finally:con.close()

def local_upload_status(db=None):
    con=connect(db);tables(con)
    rows=[dict(r) for r in con.execute("SELECT root,count(*) as documents,coalesce(sum(evidence_count),0) as evidences,max(synced_at) as last_sync FROM source_files WHERE root LIKE 'browser-folder:%' GROUP BY root ORDER BY root")]
    con.close();return rows
