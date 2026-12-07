"""Read-only source directory index, incremental sync, with explicit allowlisted roots."""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from engine import SUPPORTED, extract, content_fingerprint
from assistant_core import connect

MAX_FILE_BYTES=15_000_000
MAX_FILES=3000

def allowed_roots():
    raw=os.getenv('BRIDGE_ALLOWED_ROOTS','')
    if raw.strip():
        return [Path(p).expanduser().resolve() for p in raw.split(os.pathsep) if p.strip()]
    # Default limited to the current user's home work directory, not the entire filesystem.
    return [(Path.home()/'work').resolve()]

def validate_source(raw):
    source=Path(raw).expanduser()
    if source.is_symlink():raise ValueError('심볼릭 링크 폴더는 등록할 수 없습니다.')
    source=source.resolve(strict=True)
    if not source.is_dir():raise ValueError('디렉터리를 지정해야 합니다.')
    if not any(source == root or root in source.parents for root in allowed_roots()):
        raise ValueError('허용된 루트 디렉터리 밖입니다. BRIDGE_ALLOWED_ROOTS 설정을 확인하세요.')
    if source == Path(__file__).resolve().parents[1] or source in Path(__file__).resolve().parents[1].parents:
        raise ValueError('프로젝트 전체 폴더를 자료 폴더로 지정하지 마세요.')
    return source

def tables(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS source_files (
      root TEXT NOT NULL, relative_path TEXT NOT NULL, sha256 TEXT NOT NULL,
      size INTEGER NOT NULL, synced_at TEXT NOT NULL,
      status TEXT NOT NULL, evidence_count INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(root, relative_path));
    CREATE TABLE IF NOT EXISTS source_evidence (
      root TEXT NOT NULL, relative_path TEXT NOT NULL, evidence_id TEXT NOT NULL,
      PRIMARY KEY(root,relative_path,evidence_id));
    ''')

def drop_file_evidence(con,root,rel):
    """Forget one registered file's evidence. A row another registered file still points to (same
    evidence ID from an older version or another folder) is kept, so no other folder loses evidence."""
    ids=[r[0] for r in con.execute('SELECT evidence_id FROM source_evidence WHERE root=? AND relative_path=?',(root,rel))]
    con.execute('DELETE FROM source_evidence WHERE root=? AND relative_path=?',(root,rel))
    for ident in ids:
        if not con.execute('SELECT 1 FROM source_evidence WHERE evidence_id=? LIMIT 1',(ident,)).fetchone():
            con.execute('DELETE FROM knowledge WHERE id=?',(ident,))

def stored_intact(con,root,rel,expected):
    """True when every evidence row of an unchanged file is still stored (else it is re-read)."""
    found=con.execute('SELECT count(*) FROM source_evidence s JOIN knowledge k ON k.id=s.evidence_id '
                      'WHERE s.root=? AND s.relative_path=?',(root,rel)).fetchone()[0]
    return found==(expected or 0)

def index_files(raw):
    """-> (root, files, skipped, present, complete).

    present: every supported file seen, including ones not read (too large, unreadable), so they
    are never mistaken for deleted. complete: False when the walk stopped early (file limit) or a
    folder could not be listed — then nobody can tell which missing files were really deleted."""
    root=validate_source(raw)
    files=[]; skipped=[]; present=set(); complete=True
    def walk_error(error):
        nonlocal complete
        complete=False
        skipped.append(f'폴더를 읽지 못함: {getattr(error, "filename", "") or error} ({type(error).__name__})')
    for directory, subdirs, filenames in os.walk(root, onerror=walk_error, followlinks=False):
        subdirs[:]=sorted(d for d in subdirs if not (Path(directory)/d).is_symlink() and d not in ('.git','.runtime','__pycache__'))
        for name in sorted(filenames):
            p=Path(directory)/name
            if p.is_symlink() or p.suffix.lower() not in SUPPORTED:continue
            rel=p.relative_to(root).as_posix()
            try:
                if not p.resolve().is_relative_to(root):continue
                if len(files)>=MAX_FILES:
                    skipped.append(f'파일 최대 {MAX_FILES}개 제한 도달 — 나머지 파일은 이번에 확인하지 않았습니다')
                    return root,files,skipped,present,False
                present.add(rel)
                sz=p.stat().st_size
                if sz>MAX_FILE_BYTES:
                    skipped.append(f'{rel}: 파일 크기 제한 {MAX_FILE_BYTES//1_000_000}MB 초과 (기존 등록 자료는 유지)')
                    continue
                files.append((p,rel,sz))
            except OSError as ex:skipped.append(f'{rel}: 읽지 못함 ({type(ex).__name__}, 기존 등록 자료는 유지)')
    return root,files,skipped,present,complete

def preview(raw,db=None):
    root,files,skipped,_,_=index_files(raw)
    con=connect(db);tables(con)
    past={r['relative_path']:r['sha256'] for r in con.execute('SELECT relative_path,sha256 FROM source_files WHERE root=?',(str(root),))}
    con.close()
    result=[]
    for p,rel,sz in files:
        result.append({'file':rel,'bytes':sz,'status':'등록됨' if rel in past else '신규'})
    return {'root':str(root),'files':result,'skipped':skipped,'previous':len(past)}

def sync(raw,db=None,remove_deleted=True):
    root,files,skipped,present,complete=index_files(raw)
    con=connect(db);tables(con)
    prev={r['relative_path']:dict(r) for r in con.execute('SELECT * FROM source_files WHERE root=?',(str(root),))}
    changed=0;unchanged=0;errors=[];warnings=[];count=0
    observed=set()
    try:
        for p,rel,sz in files:
            observed.add(rel)
            try:
                data=p.read_bytes()  # Never write to input files
                digest=content_fingerprint(rel, data)
                if (rel in prev and prev[rel]['sha256']==digest and prev[rel]['status']=='ok'
                        and stored_intact(con,str(root),rel,prev[rel]['evidence_count'])):
                    unchanged+=1;continue
                # Display keeps the short folder name; the evidence ID is namespaced by the full root,
                # so 'dept-a/materials' and 'dept-b/materials' never share evidence.
                display_name=f'{root.name}/{rel}'
                evidences,logs=extract([(display_name,data)],namespace=str(root))
                if any(x.startswith('오류:') for x in logs):
                    errors.extend(logs);continue
                file_warnings=[line for line in logs if line.startswith('경고:')]
                warnings.extend(file_warnings)
                with con:
                    drop_file_evidence(con,str(root),rel)
                    for e in evidences:
                        con.execute('INSERT OR REPLACE INTO knowledge VALUES(?,?,?,?,?,?)', (e.id,e.filename,e.location,e.text,e.category,datetime.now().isoformat(timespec='seconds')))
                        con.execute('INSERT INTO source_evidence VALUES(?,?,?)',(str(root),rel,e.id))
                    con.execute('INSERT OR REPLACE INTO source_files VALUES(?,?,?,?,?,?,?)',
                        (str(root),rel,digest,sz,datetime.now().isoformat(timespec='seconds'),'fallback' if file_warnings else 'ok',len(evidences)))
                count+=len(evidences);changed+=1
            except Exception as exc:errors.append(f'{rel}: {type(exc).__name__}: {exc}')
        removed=0
        if remove_deleted and not complete:
            # A partial scan cannot prove deletion: keep everything registered before.
            kept=len(set(prev)-present)
            if kept:
                warnings.append(f'경고: 폴더를 끝까지 확인하지 못해 이번에 보이지 않은 기존 자료 {kept}개를 삭제하지 않고 유지했습니다.')
        elif remove_deleted:
            for rel in set(prev)-present:
                with con:
                    drop_file_evidence(con,str(root),rel)
                    con.execute('DELETE FROM source_files WHERE root=? AND relative_path=?',(str(root),rel))
                removed+=1
        evidence_ids=[r[0] for rel in sorted(observed) for r in con.execute(
            'SELECT evidence_id FROM source_evidence WHERE root=? AND relative_path=?',(str(root),rel))]
        return {'root':str(root),'scanned':len(files),'changed':changed,'unchanged':unchanged,'removed':removed,'new_evidences':count,'skipped':skipped,'errors':errors,'warnings':warnings,
                'evidence_ids':evidence_ids,'complete':complete}
    finally:con.close()

def source_status(db=None):
    con=connect(db);tables(con)
    result=[dict(r) for r in con.execute('SELECT root, count(*) as documents, sum(evidence_count) as evidences, max(synced_at) as last_sync FROM source_files GROUP BY root ORDER BY root')]
    con.close();return result
