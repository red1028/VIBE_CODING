"""Launch/stop Streamlit under JupyterHub jupyter-server-proxy.

Run with the SAME Python interpreter used by this notebook and Jupyter server.
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
import http.client

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / '.runtime'

def is_running(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False

def local_health(port):
    """Health check of the app on this machine only (fixed host 127.0.0.1, HTTP, no URL parsing)."""
    connection = http.client.HTTPConnection('127.0.0.1', int(port), timeout=2)
    try:
        connection.request('GET', '/_stcore/health')
        return connection.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()

def proxy_url(port):
    prefix = os.environ.get('JUPYTERHUB_SERVICE_PREFIX', '').strip()
    if prefix:
        return prefix.rstrip('/') + f'/proxy/{port}/'
    return f'/proxy/{port}/ (JUPYTERHUB_SERVICE_PREFIX 미설정: JupyterHub 사용자 서버 URL 뒤에 붙이세요)'

def get_pid(port):
    try:
        return int((RUN_DIR / f'streamlit-{port}.pid').read_text().strip())
    except (ValueError, OSError):
        return None

def start(port):
    RUN_DIR.mkdir(exist_ok=True)
    pid = get_pid(port)
    if local_health(port):
        print(f'이미 {port} 포트에서 웹 서비스가 응답합니다 (PID: {pid or "미확인"}).')
        print('프록시 주소:', proxy_url(port))
        return 0
    if pid and is_running(pid):
        print(f'이전 실행 프로세스(PID={pid})가 있지만 건강검사에 응답하지 않습니다. 로그를 확인하세요.')
        return 1
    log = RUN_DIR / f'streamlit-{port}.log'
    command = [sys.executable, '-m', 'streamlit', 'run', str(ROOT / 'app' / 'main.py'),
               '--server.address=127.0.0.1', f'--server.port={port}',
               '--server.headless=true', '--browser.gatherUsageStats=false',
               '--server.fileWatcherType=none']
    try:
        with log.open('ab') as out:
            proc = subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                                    start_new_session=True, stdin=subprocess.DEVNULL)
    except OSError as exc:
        print('시작 실패:', exc)
        return 1
    (RUN_DIR / f'streamlit-{port}.pid').write_text(str(proc.pid))
    for _ in range(30):
        if local_health(port):
            print('시작 성공. PID:', proc.pid)
            print('JupyterHub 프록시 주소:', proxy_url(port))
            print('로그:', log)
            return 0
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    print('실행 확인 실패. 로그를 확인하세요:', log)
    print(log.read_text(errors='replace')[-1500:] if log.exists() else '')
    return 1

def stop(port):
    pid = get_pid(port)
    if not pid or not is_running(pid):
        print('기록된 실행 프로세스가 없습니다.')
        return 0
    try:
        os.killpg(pid, signal.SIGTERM)
        print(f'종료 신호 전달 (PID {pid})')
        (RUN_DIR / f'streamlit-{port}.pid').unlink(missing_ok=True)
        return 0
    except (OSError, ProcessLookupError) as exc:
        print('종료 실패:', exc)
        return 1

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['start', 'status', 'stop'], nargs='?', default='start')
    parser.add_argument('--port', type=int, default=8501)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('포트는 1024~65535 범위여야 합니다.')
    if args.action == 'start':
        return start(args.port)
    if args.action == 'stop':
        return stop(args.port)
    pid = get_pid(args.port)
    print('상태:', '정상 응답' if local_health(args.port) else '중지 또는 미응답')
    print('PID:', pid)
    print('주소:', proxy_url(args.port))
    return 0

if __name__ == '__main__':
    sys.exit(main())
