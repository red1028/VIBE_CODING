"""AI model files: which ones are on this PC, which one is used, and getting one here.

The app package does not carry a model (repository size). Two ways in, both checked by SHA-256:
  1. PC with internet: the user presses '받기' -> pinned official URL, resumable, verified, installed.
  2. Closed network: copy the .gguf (e.g. from USB) into a models folder -> verified on first sight.
Nothing is downloaded on its own: the network is used only after the user presses the button, and
only the pinned HTTPS addresses in assets/ai/manifest.json are allowed.

Search order: the user data folder (downloads; survives app updates), then the app folder's models/.
BRIDGE_LOCAL_MODEL (admin/build override) bypasses selection and verification.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from urllib.parse import urlparse

DEFAULT_KEY = 'gemma4'
CHUNK = 8 * 1024 * 1024
SPARE_BYTES = 300_000_000
_JOBS: dict = {}
_LOCK = threading.Lock()


def _resources():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))


def _product_root():
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def data_dir():
    from assistant_core import DEFAULT_DB
    return Path(os.getenv('BRIDGE_DB_PATH', str(DEFAULT_DB))).parent


def user_models_dir():
    return data_dir() / 'models'


def app_models_dir():
    return _product_root() / 'models'


def model_dirs():
    return list(dict.fromkeys([user_models_dir(), app_models_dir()]))


def _valid_entry(entry):
    url = urlparse(str(entry.get('url', '')))
    safe_url = url.scheme == 'https' or (url.scheme == 'http' and url.hostname == '127.0.0.1')   # 127.0.0.1: tests
    return (safe_url and re.fullmatch(r'[0-9a-f]{64}', str(entry.get('sha256', ''))) is not None
            and isinstance(entry.get('size'), int) and entry['size'] > 0
            and re.fullmatch(r'[A-Za-z0-9._-]+\.gguf', str(entry.get('filename', ''))) is not None)


def catalog():
    """{key: entry} — the default model (the 'model' of the manifest: Gemma 4 E2B) first, then optional models
    (HyperCLOVA X SEED 1.5B, EXAONE 4.0 1.2B)."""
    manifest = json.loads((_resources() / 'assets/ai/manifest.json').read_text(encoding='utf-8'))
    entries = {DEFAULT_KEY: dict(manifest['model']), **manifest.get('optional_models', {})}
    return {key: dict(entry, key=key, default=key == DEFAULT_KEY) for key, entry in entries.items() if _valid_entry(entry)}


def default_key(entries=None):
    """The key marked default in the catalog (DEFAULT_KEY unless a catalog says otherwise)."""
    try:
        entries = catalog() if entries is None else entries
    except (OSError, ValueError, KeyError):
        return DEFAULT_KEY
    return next((key for key, entry in entries.items() if entry.get('default')), DEFAULT_KEY)


# ---- verification (cached next to the file, keyed by size and modification time) ---------------------

def _sidecar(path):
    return Path(path).with_name(Path(path).name + '.verified.json')


def _fallback_cache():
    return data_dir() / 'models_verified.json'


def _recall(path):
    try:
        value = json.loads(_sidecar(path).read_text(encoding='utf-8'))
        if isinstance(value, dict):
            return value
    except (OSError, ValueError):
        pass
    try:                                       # read-only app folder: result kept in the user data folder
        return json.loads(_fallback_cache().read_text(encoding='utf-8')).get(str(Path(path).resolve()))
    except (OSError, ValueError, AttributeError):
        return None


def _remember(path, digest):
    path = Path(path)
    stat = path.stat()
    record = {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns, 'sha256': digest}
    try:
        _sidecar(path).write_text(json.dumps(record), encoding='utf-8')
        return
    except OSError:
        pass
    try:
        cache = json.loads(_fallback_cache().read_text(encoding='utf-8')) if _fallback_cache().is_file() else {}
        cache[str(path.resolve())] = record
        _fallback_cache().parent.mkdir(parents=True, exist_ok=True)
        _fallback_cache().write_text(json.dumps(cache, indent=1), encoding='utf-8')
    except (OSError, ValueError):
        pass                                   # verification still holds for this run


def sha256_of(path, progress=None):
    h = hashlib.sha256()
    done = 0
    with Path(path).open('rb') as handle:
        while block := handle.read(CHUNK):
            h.update(block)
            done += len(block)
            if progress:
                progress(done)
    return h.hexdigest()


def is_verified(path, entry, compute=True):
    """True when the file is exactly the pinned model. Hashes at most once per file version."""
    path = Path(path)
    try:
        stat = path.stat()
    except OSError:
        return False
    if stat.st_size != entry['size']:
        return False
    seen = _recall(path)
    if seen and seen.get('size') == stat.st_size and seen.get('mtime_ns') == stat.st_mtime_ns:
        return seen.get('sha256') == entry['sha256']
    if not compute:
        return False
    digest = sha256_of(path)
    _remember(path, digest)
    return digest == entry['sha256']


def _is_gguf(path):
    try:
        with Path(path).open('rb') as handle:
            return handle.read(4) == b'GGUF'
    except OSError:
        return False


# ---- what is on this PC ------------------------------------------------------------------------------

def scan(compute=True):
    """Every model this PC could use, catalog first:
    {key, label, entry, path, state: ready|missing|mismatch|downloading|unverified, custom, bad_copies}.
    Every copy of a catalog model is checked: a damaged copy in one folder never hides a good one in
    another; damaged copies are listed so the screen can say where they are."""
    items, known = [], set()
    for key, entry in catalog().items():
        known.add(entry['filename'].lower())
        copies = [d / entry['filename'] for d in model_dirs() if (d / entry['filename']).is_file()]
        good = next((c for c in copies if is_verified(c, entry, compute)), None)
        bad = copies[:copies.index(good)] if good else copies     # checked in order; these failed
        job = job_status(key)
        if job.get('state') in ('running', 'verifying'):
            state, path = 'downloading', good
        elif good:
            state, path = 'ready', good
        elif copies:
            state, path = 'mismatch', copies[0]
        else:
            state, path = 'missing', None
        items.append({'key': key, 'label': entry['label'], 'entry': entry, 'path': path, 'state': state,
                      'custom': False, 'bad_copies': bad})
    for folder in model_dirs():
        for path in sorted(folder.glob('*.gguf')) if folder.is_dir() else []:
            if path.name.lower() in known or not _is_gguf(path):
                continue
            known.add(path.name.lower())
            items.append({'key': 'file:' + path.name, 'label': path.stem, 'entry': None, 'path': path,
                          'state': 'unverified', 'custom': True, 'bad_copies': []})
    return items


def _settings_path():
    return data_dir() / 'ai_model.json'


def selected_key():
    try:
        value = json.loads(_settings_path().read_text(encoding='utf-8')).get('selected')
        return value if isinstance(value, str) else default_key()
    except (OSError, ValueError, AttributeError):
        return default_key()


def select(key):
    usable = {item['key'] for item in scan() if item['state'] in ('ready', 'unverified')}
    if key not in usable:
        raise ValueError('이 PC에 준비된 모델만 고를 수 있습니다. 먼저 모델을 받거나 models 폴더에 넣어 주세요.')
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'selected': key}), encoding='utf-8')


def active_model():
    """(path, key, label) of the model to use now, or (None, None, None) when none is ready.
    Order: BRIDGE_LOCAL_MODEL -> the user's choice -> the default model -> any verified catalog model -> a custom file (e.g. a model
    file an earlier version installed)."""
    override = os.getenv('BRIDGE_LOCAL_MODEL')
    if override:
        return Path(override), 'env', Path(override).name
    items = [i for i in scan() if i['state'] in ('ready', 'unverified')]
    by_key = {i['key']: i for i in items}
    for key in (selected_key(), default_key()):
        if key in by_key:
            return by_key[key]['path'], key, by_key[key]['label']
    ordered = [i for i in items if not i['custom']] + [i for i in items if i['custom']]
    if ordered:
        return ordered[0]['path'], ordered[0]['key'], ordered[0]['label']
    return None, None, None


def expected_path():
    """Where the default model is looked for (for messages when nothing is ready)."""
    entries = catalog()
    return app_models_dir() / entries[default_key(entries)]['filename']


# ---- download (only when the user asks) --------------------------------------------------------------

def job_status(key):
    with _LOCK:
        return dict(_JOBS.get(key, {}))


def _update(key, **values):
    with _LOCK:
        _JOBS.setdefault(key, {}).update(values)


def cancel(key):
    _update(key, cancel=True)


def start_download(key):
    entry = catalog().get(key)
    if entry is None:
        raise ValueError('받을 수 있는 모델 목록에 없는 모델입니다.')
    with _LOCK:
        if _JOBS.get(key, {}).get('state') in ('running', 'verifying'):
            return
        _JOBS[key] = {'state': 'running', 'done': 0, 'total': entry['size'], 'message': '', 'cancel': False,
                      'started': time.monotonic()}
    threading.Thread(target=_download, args=(key, entry), daemon=True, name=f'workbaton-model-{key}').start()


def _download(key, entry, folder=None):
    import socket
    import requests
    folder = Path(folder or user_models_dir())
    final, part = folder / entry['filename'], folder / (entry['filename'] + '.part')
    try:
        folder.mkdir(parents=True, exist_ok=True)
        have = part.stat().st_size if part.is_file() else 0
        if have > entry['size']:
            part.unlink(); have = 0
        if shutil.disk_usage(folder).free < entry['size'] - have + SPARE_BYTES:
            raise OSError(f'디스크 여유 공간이 부족합니다. 약 {(entry["size"] - have + SPARE_BYTES) / 1e9:.1f}GB가 필요합니다.')
        if have < entry['size']:
            headers = {'User-Agent': 'WorkBaton-model/1.0'}
            if have:
                headers['Range'] = f'bytes={have}-'
            from https_fetch import open_url
            response = open_url(entry['url'], headers=headers, timeout=60)     # HTTPS only, redirects too
            try:
                if have and response.status != 206:      # server ignored the range: start over
                    have = 0
                out = part.open('ab' if have else 'wb')
                try:
                    _update(key, done=have)
                    while block := response.read(CHUNK):
                        if job_status(key).get('cancel'):
                            _update(key, state='cancelled', message='받기를 멈췄습니다. 다시 누르면 이어서 받습니다.')
                            return
                        out.write(block)
                        have += len(block)
                        _update(key, done=have)
                finally:
                    out.close()
            finally:
                response.close()
            if have < entry['size']:                     # the body ended early: keep the part, resume later
                raise _Interrupted(f'{have:,} / {entry["size"]:,} bytes')
        _update(key, state='verifying', done=entry['size'])
        digest = sha256_of(part)
        if digest != entry['sha256'] or part.stat().st_size != entry['size']:
            part.unlink(missing_ok=True)
            raise ValueError('받은 파일이 공식 모델과 다릅니다(SHA-256 불일치). 설치하지 않았습니다. 다시 받아 주세요.')
        part.replace(final)
        _remember(final, digest)
        _update(key, state='done', message='받기와 무결성 확인을 마쳤습니다.')
    except (_Interrupted, requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError) as exc:
        _update(key, state='error', message='받는 중에 연결이 끊겼습니다. 받은 부분은 남겨 두었으니 [인터넷에서 받기]를 다시 누르면 '
                                            f'이어서 받습니다. ({type(exc).__name__})')
    except (socket.gaierror, ConnectionError, TimeoutError, requests.ConnectionError, requests.Timeout) as exc:
        _update(key, state='error', message='인터넷에 연결하지 못했습니다. 폐쇄망이라면 아래 ‘USB로 넣기’ 방법을 쓰세요. '
                                            f'받던 부분은 남겨 두어 다시 누르면 이어서 받습니다. ({type(exc).__name__})')
    except (OSError, ValueError) as exc:
        _update(key, state='error', message=str(exc))
    except Exception as exc:                             # e.g. urllib3 ProtocolError raised mid-read
        _update(key, state='error', message='받는 중 문제가 생겼습니다. 받은 부분은 남겨 두었으니 다시 누르면 이어서 받습니다. '
                                            f'({type(exc).__name__})')
    finally:
        if job_status(key).get('state') in ('running', 'verifying'):   # never leave a job stuck as running
            _update(key, state='error', message='받기가 중간에 멈췄습니다. 다시 누르면 이어서 받습니다.')


class _Interrupted(Exception):
    """The server closed the connection before the whole file arrived."""


def open_folder(path):
    """Show the folder in Windows Explorer (the user copies a model file there)."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        os.startfile(str(path))           # noqa: S606 — local folder chosen by the app, not user input
        return True
    return False
