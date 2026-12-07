"""Desktop entry point, also used by the bundled executable (no system Python needed)."""
from __future__ import annotations
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.request import ProxyHandler, build_opener
import webbrowser


def configure_paths():
    resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    if os.name == 'nt':
        data = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'BRIDGE_AI/WorkBaton'
    elif sys.platform == 'darwin':
        data = Path.home() / 'Library/Application Support/BRIDGE_AI/WorkBaton'
    else:
        data = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'workbaton'
    data = Path(os.environ.get('BRIDGE_DATA_DIR', str(data)))
    data.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('BRIDGE_DB_PATH', str(data / 'bridge.sqlite3'))
    # Includes extracted Streamlit app sources and OCR resources, not mutable user data.
    sys.path.insert(0, str(resources / 'app'))
    return resources


def available_port():
    for port in range(8501, 8511):
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    raise RuntimeError('해빈살려 로컬 포트(8501~8510)를 사용할 수 없습니다.')


def open_when_ready(port):
    opener = build_opener(ProxyHandler({}))
    for _ in range(120):
        try:
            with opener.open(f'http://127.0.0.1:{port}/_stcore/health', timeout=1) as response:
                if response.read() == b'ok':
                    webbrowser.open(f'http://127.0.0.1:{port}')
                    return
        except OSError:
            pass
        time.sleep(0.5)


def main():
    if len(sys.argv)>1 and sys.argv[1]=='--self-test':
        resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        sys.path.insert(0, str(resources / 'app'))
        from distribution_check import run_checks
        raise SystemExit(run_checks(Path(sys.argv[2]).resolve()))
    if len(sys.argv)>1 and sys.argv[1]=='--ai-worker':
        resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        sys.path.insert(0,str(resources/'app'))
        from engine_worker import worker_main
        raise SystemExit(worker_main(sys.argv[2]))
    if len(sys.argv)>1 and sys.argv[1]=='--pick-folder':
        resources = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        sys.path.insert(0,str(resources/'app'))
        from folder_picker import dialog_main
        raise SystemExit(dialog_main(sys.argv[2] if len(sys.argv)>2 else None))
    resources = configure_paths()
    os.chdir(resources)
    port = available_port()
    threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    from streamlit.web import cli
    sys.argv = ['streamlit', 'run', str(resources / 'app/main.py'),
                '--global.developmentMode=false', '--server.address=127.0.0.1',
                f'--server.port={port}', '--server.headless=true', '--browser.gatherUsageStats=false']
    cli.main()


if __name__ == '__main__':
    main()
