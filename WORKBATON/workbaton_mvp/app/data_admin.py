"""What Work Baton keeps on this PC, and starting over (new handover / full reset) while the app runs.

Nothing here touches original documents, agency settings, the agency form template or AI model files.
A backup is taken with SQLite's online backup API (safe while the app is open); deleted rows are
overwritten (secure_delete) and the files are compacted, so removed text does not linger on disk.
"""
from __future__ import annotations
from datetime import datetime
import os
from pathlib import Path
import sqlite3

HANDOVER_TABLES = ('handover', 'guide_notes')
BRIDGE_TABLES = ('handover', 'guide_notes', 'knowledge', 'tasks', 'inbox', 'reports', 'approvals',
                 'source_files', 'source_evidence')
INDEX_TABLES = ('pc_files', 'pc_roots')          # pc_files first (pc_roots is referenced); FTS follows by trigger
LABELS = {'handover': '저장한 인수인계서', 'guide_notes': '전임자 보충 설명(이력 포함)', 'knowledge': '보관한 자료 근거',
          'tasks': '업무 일정', 'inbox': '알림', 'reports': '보고서 초안', 'approvals': '승인 기록',
          'source_files': '등록한 폴더의 파일', 'source_evidence': '파일-근거 연결', 'pc_files': '내 PC 파일 찾기 색인 파일',
          'pc_roots': '내 PC 파일 찾기 등록 폴더'}


def _bridge_path():
    from assistant_core import DEFAULT_DB
    return Path(os.getenv('BRIDGE_DB_PATH', str(DEFAULT_DB)))


def _index_path():
    from file_index import database_path
    return Path(database_path())


def _open(kind):
    if kind == 'bridge':
        from assistant_core import connect
        from source_manager import tables
        con = connect(); tables(con)
        return con
    from file_index import connect_index
    return connect_index()


def _existing(con, names):
    present = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return [n for n in names if n in present]


def summary():
    """[(label, count)] of everything stored, in a fixed order."""
    rows = []
    for kind, names in (('bridge', BRIDGE_TABLES), ('index', INDEX_TABLES)):
        con = _open(kind)
        try:
            for name in _existing(con, names):
                rows.append((LABELS[name], con.execute(f'SELECT count(*) FROM {name}').fetchone()[0]))
        finally:
            con.close()
    return rows


def data_dir():
    return _bridge_path().parent


def backup():
    """Consistent copies of both databases into <data>/backups/<time>/ (works while the app runs)."""
    target = data_dir() / 'backups' / datetime.now().strftime('%Y%m%d-%H%M%S')
    target.mkdir(parents=True, exist_ok=True)
    for kind, path in (('bridge', _bridge_path()), ('index', _index_path())):
        if not path.is_file():
            continue
        source = _open(kind)
        copy = sqlite3.connect(target / path.name)
        try:
            source.backup(copy)
        finally:
            copy.close(); source.close()
    return target


def _index_busy():
    try:
        from index_jobs import JOBS
        return any(job['state'] in ('queued', 'scanning', 'indexing') for job in JOBS.snapshots(_index_path()))
    except Exception:            # no index module or no jobs: nothing running
        return False


def _clear(kind, names):
    con = _open(kind)
    try:
        con.execute('PRAGMA secure_delete=ON')               # overwrite removed text instead of leaving it
        with con:
            for name in _existing(con, names):
                con.execute(f'DELETE FROM {name}')
            if kind == 'index' and _existing(con, ['pc_file_fts']):
                con.execute("INSERT INTO pc_file_fts(pc_file_fts) VALUES('rebuild')")
        try:
            con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            con.execute('VACUUM')
        except sqlite3.OperationalError:
            pass                                              # another reader is open: rows are already gone
    finally:
        con.close()


def start_new_handover(keep_backup=True):
    """Forget the saved handover and the predecessor's notes; keep materials, schedules and the index."""
    saved = backup() if keep_backup else None
    _clear('bridge', HANDOVER_TABLES)
    return saved


def reset_all(keep_backup=True):
    """Remove every business record from both databases. Raises ValueError while indexing runs."""
    if _index_busy():
        raise ValueError('내 PC 파일 찾기 색인 작업이 진행 중입니다. 끝나거나 멈춘 뒤 다시 초기화해 주세요.')
    saved = backup() if keep_backup else None
    _clear('bridge', BRIDGE_TABLES)
    _clear('index', INDEX_TABLES)
    return saved


SESSION_KEYS = ('evidences', 'report', 'approved', 'logs', 'editor', 'editor_view', 'editor_view_source',
                'scope_review', 'scope_proposal', 'before_scope_review', 'before_ai_classification', 'scope_settings',
                'demo_session', 'demo_guide_notes', 'handover_question', 'classification_method', 'source_sync_summary',
                'source_preview')


def clear_session(state):
    """Empty the open handover on screen too (the stored copy is already gone)."""
    for key in SESSION_KEYS:
        state.pop(key, None)
    state.update(evidences=[], report='', approved=False, logs=[])
