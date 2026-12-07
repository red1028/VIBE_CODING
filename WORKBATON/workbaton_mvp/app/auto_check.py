"""Automatic deadline check while WorkBaton is running — no command line, no extra worker.

The user picks an interval on screen (off / 1h / 3h / daily). A single background
thread per app process checks on start and then at that interval. run_due() is
idempotent and local: it only adds reminders and draft reports to this PC's DB
(no mail, messenger, or approval). BRIDGE_AUTO_CHECK=0 disables the thread (tests).
"""
from __future__ import annotations
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import threading

INTERVALS = {0: '끄기', 1: '1시간마다', 3: '3시간마다', 24: '하루 한 번'}
DEFAULT_HOURS = 1
POLL_SECONDS = 60
_LOCK = threading.Lock()
_THREAD = None


def _base():
    from assistant_core import DEFAULT_DB
    return Path(os.getenv('BRIDGE_DB_PATH', str(DEFAULT_DB))).parent


def _read(name, default):
    try:
        return json.loads((_base() / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _write(name, value):
    path = _base() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def interval_hours():
    value = _read('auto_check.json', {}).get('interval_hours', DEFAULT_HOURS)
    return value if value in INTERVALS else DEFAULT_HOURS


def set_interval(hours):
    if hours not in INTERVALS:
        raise ValueError('자동 확인 주기를 다시 선택해 주세요.')
    _write('auto_check.json', {'interval_hours': hours})


def state():
    """{'last_run': iso or None, 'result': {...}, 'error': str or None}"""
    return _read('auto_check_state.json', {'last_run': None, 'result': None, 'error': None})


def next_run(now=None):
    hours = interval_hours()
    if not hours:
        return None
    last = state().get('last_run')
    now = now or datetime.now()
    return now if not last else max(now, datetime.fromisoformat(last) + timedelta(hours=hours))


def check_now(now=None):
    """Run one check and remember when and what it found."""
    from assistant_core import run_due
    now = now or datetime.now()
    with _LOCK:
        try:
            result = run_due(today=now.date())
            _write('auto_check_state.json', {'last_run': now.isoformat(timespec='seconds'), 'result': result, 'error': None})
            return result
        except Exception as exc:   # keep the app running; show the reason on screen
            _write('auto_check_state.json', {'last_run': now.isoformat(timespec='seconds'), 'result': None,
                                             'error': f'{type(exc).__name__}: {exc}'[:300]})
            return None


def due(now=None):
    target = next_run(now)
    return target is not None and target <= (now or datetime.now())


def _loop(stop):
    while not stop.is_set():
        if due():
            check_now()
        stop.wait(POLL_SECONDS)


def start_background():
    """Start once per process. Safe to call on every Streamlit rerun."""
    global _THREAD
    if os.getenv('BRIDGE_AUTO_CHECK', '1') == '0':
        return False
    with _LOCK:
        if _THREAD is not None and _THREAD.is_alive():
            return False
        _THREAD = threading.Thread(target=_loop, args=(threading.Event(),), daemon=True, name='workbaton-auto-check')
        _THREAD.start()
        return True
