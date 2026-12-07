"""Hand a handover to another PC: export a package, validate it and continue on the new PC.

The package carries the reviewed draft, every evidence item (text, file name, location),
the scope review, the confirmation state and the predecessor's notes with history.
It does NOT carry the original files: the successor can review, ask, edit and export,
but cannot re-read originals, re-run OCR or rebuild the PC file index from a package.
"""
from __future__ import annotations
import json

from engine import Evidence

FORMAT = 'workbaton-handover-package'
VERSION = 1
MAX_BYTES = 60_000_000
MAX_EVIDENCES = 100_000          # the same limits apply to export and import (60MB is usually reached first)
NOTE_FIELDS = ('question_id', 'question', 'answer', 'author', 'updated_at')
TOO_BIG = ('인수인계 패키지가 너무 커서 다른 PC에서 불러올 수 없습니다(근거 {count:,}건 · {size} / 한도 근거 {limit:,}건·60MB). '
           '업무 범위·자료 선별로 인수받을 업무만 고른 뒤 다시 내려받아 주세요.')


def build_package(report, evidences, scope_review, approved, notes, history):
    """Raises ValueError (Korean) when the package could not be imported back."""
    evidences = list(evidences)
    if len(evidences) > MAX_EVIDENCES:
        raise ValueError(TOO_BIG.format(count=len(evidences), size='크기 확인 전', limit=MAX_EVIDENCES))
    return {'format': FORMAT, 'version': VERSION, 'approved': bool(approved), 'report': report,
            'evidences': [dict(id=e.id, filename=e.filename, location=e.location, text=e.text, category=e.category)
                          for e in evidences],
            'scope_review': scope_review, 'predecessor_notes': list(notes), 'predecessor_note_history': list(history)}


def package_bytes(package):
    """The downloadable JSON; ValueError when it exceeds what load_package accepts."""
    import json as _json
    data = _json.dumps(package, ensure_ascii=False, indent=2).encode('utf-8')
    if len(data) > MAX_BYTES:
        raise ValueError(TOO_BIG.format(count=len(package.get('evidences', [])), size=f'{len(data) / 1e6:.0f}MB',
                                        limit=MAX_EVIDENCES))
    return data


def _string(value, field, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f'패키지의 {field} 값이 올바르지 않습니다.')
    return value


def _check_types(raw):
    """Compare and iterate only after the JSON types are right (Codex review: '1' > 1 raised TypeError)."""
    if not isinstance(raw.get('format', FORMAT), str):
        raise ValueError('패키지의 형식 표시(format)가 올바르지 않습니다.')
    version = raw.get('version', VERSION)
    if isinstance(version, bool) or not isinstance(version, int):  # bool is an int subclass in Python
        raise ValueError('패키지의 버전(version)이 숫자가 아닙니다. 해빈살려에서 내려받은 패키지를 그대로 넣어 주세요.')
    if not isinstance(raw.get('approved', False), bool):
        raise ValueError('패키지의 확인 완료 표시(approved)가 올바르지 않습니다.')
    for key, label in (('predecessor_notes', '전임자 보충 설명'), ('predecessor_note_history', '전임자 보충 설명 이력')):
        if raw.get(key) is not None and not isinstance(raw.get(key), list):
            raise ValueError(f'패키지의 {label} 항목이 목록 형식이 아닙니다.')


def load_package(data):
    """Validate an uploaded package (bytes) and return a clean dict. Raises ValueError in Korean.
    Nothing is written here, so a rejected package leaves the open handover untouched."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError('패키지 파일이 비었거나 60MB를 넘습니다.')
    try:
        raw = json.loads(data.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError):
        raise ValueError('해빈살려 인수인계 패키지(JSON) 파일이 아닙니다.') from None
    if not isinstance(raw, dict) or not isinstance(raw.get('evidences'), list) or 'report' not in raw:
        raise ValueError('해빈살려 인수인계 패키지 형식이 아닙니다. ‘전체 인수인계 패키지 JSON’으로 받은 파일을 넣어 주세요.')
    _check_types(raw)
    if raw.get('format', FORMAT) != FORMAT:
        raise ValueError('해빈살려 인수인계 패키지가 아닙니다. ‘전체 인수인계 패키지 JSON’으로 받은 파일을 넣어 주세요.')
    if raw.get('version', VERSION) > VERSION:
        raise ValueError('이 해빈살려보다 새 버전에서 만든 패키지입니다. 해빈살려를 최신으로 바꿔 주세요.')
    if not raw['evidences'] or len(raw['evidences']) > MAX_EVIDENCES:
        raise ValueError('패키지에 근거가 없거나 너무 많습니다.')
    evidences, seen = [], {}
    for item in raw['evidences']:
        if not isinstance(item, dict):
            raise ValueError('패키지의 근거 항목이 올바르지 않습니다.')
        evidence = Evidence(_string(item.get('id'), '근거 번호', 64), _string(item.get('filename'), '파일 이름', 500),
                            _string(item.get('location'), '위치', 500), _string(item.get('text'), '근거 내용', 20_000),
                            _string(item.get('category', '기타'), '분류', 20))
        if evidence.id in seen:
            # Packages exported before duplicate inputs were merged can hold the same evidence twice:
            # identical copies are merged; the same number with different content is a real conflict.
            if seen[evidence.id] == (evidence.filename, evidence.location, evidence.text):
                continue
            raise ValueError(f'패키지에 같은 근거 번호가 서로 다른 내용으로 두 번 있습니다: {evidence.id}')
        seen[evidence.id] = (evidence.filename, evidence.location, evidence.text)
        evidences.append(evidence)
    report = _string(raw['report'], '인수인계서 본문', 2_000_000)
    from handover_scope import valid_review
    scope_review = raw.get('scope_review')
    scope_warning = None
    if scope_review is not None and not (isinstance(scope_review, dict) and valid_review(evidences, scope_review)):
        scope_review, scope_warning = None, '업무 선별 결과가 근거와 맞지 않아 선별 없이 불러왔습니다.'
    notes = []
    for key in ('predecessor_note_history', 'predecessor_notes'):
        for note in raw.get(key) or []:
            if isinstance(note, dict) and all(isinstance(note.get(f), str) and note.get(f) for f in NOTE_FIELDS):
                notes.append({f: note[f][:12_000] for f in NOTE_FIELDS})
        if notes:
            break                                         # full history when present, else latest notes
    masked = any('-****' in e.text or '***@' in e.text for e in evidences)
    return {'evidences': evidences, 'report': report, 'approved': raw.get('approved', False), 'scope_review': scope_review,
            'notes': notes, 'scope_warning': scope_warning, 'masked': masked}


def continue_on_this_pc(package, db=None):
    """Store the imported handover so it reopens on this PC, with the predecessor's notes.
    Returns the session-state updates for the app."""
    from assistant_core import connect, save_handover
    from handover_scope import selected_evidences
    from work_guide import context_key
    save_handover(package['report'], package['evidences'], approved=package['approved'], db=db,
                  scope_review=package['scope_review'])
    key = context_key(selected_evidences(package['evidences'], package['scope_review']))
    con = connect(db)
    try:
        with con:
            existing = {(r['question_id'], r['answer'], r['updated_at']) for r in
                        con.execute('SELECT question_id, answer, updated_at FROM guide_notes WHERE context_key=?', (key,))}
            for note in sorted(package['notes'], key=lambda n: n['updated_at']):
                if (note['question_id'], note['answer'], note['updated_at']) in existing:
                    continue                              # importing twice does not duplicate history
                con.execute('INSERT INTO guide_notes(context_key,question_id,question,answer,author,updated_at) VALUES(?,?,?,?,?,?)',
                            (key, note['question_id'], note['question'], note['answer'], note['author'], note['updated_at']))
    finally:
        con.close()
    return {'evidences': package['evidences'], 'report': package['report'], 'approved': package['approved'],
            'scope_review': package['scope_review'], 'demo_session': False, 'classification_method': '패키지에서 불러옴'}
