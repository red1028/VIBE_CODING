"""Build-PC only: bundle a pinned HWP/HWPX parser with an official, security-patched Node runtime.

Node is taken from the official nodejs.org archive unpacked under .runtime/downloads/
(e.g. .runtime/downloads/node-v24.22.2/node-v24.22.2-win-x64/). The newest one that passes
scripts/node_policy.py is used. Nothing typed on the command line is passed to a subprocess.
No setup, downloads, npm, or OCR models are invoked by the end-user application.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from kordoc_reader import VERSION
sys.path.insert(0, str(ROOT / 'scripts'))
import node_policy

DOWNLOADS = ROOT / '.runtime' / 'downloads'


def _node_tools(folder):
    """(node, npm-cli.js, LICENSE) inside an official Node archive folder, or None."""
    if os.name == 'nt':
        node, npm = folder / 'node.exe', folder / 'node_modules/npm/bin/npm-cli.js'
    else:
        node, npm = folder / 'bin/node', folder / 'lib/node_modules/npm/bin/npm-cli.js'
    license_file = folder / 'LICENSE'
    return (node, npm, license_file) if node.is_file() and npm.is_file() and license_file.is_file() else None


def find_node():
    """Newest Node under .runtime/downloads that passes the security policy -> (node, npm_cli, license, version)."""
    found = []
    for folder in DOWNLOADS.glob('node-v*/node-v*'):
        tools = _node_tools(folder)
        if not tools:
            continue
        version = subprocess.check_output([str(tools[0]), '--version'], text=True, timeout=30).strip()
        try:
            found.append((node_policy.check(version), tools, version))
        except ValueError as error:
            print(f'건너뜀: {folder.name} — {error}', flush=True)
    if not found:
        raise SystemExit('보안 기준을 통과한 공식 Node가 없습니다. nodejs.org의 Node 24 LTS 최신 zip을 SHASUMS256.txt로 확인한 뒤 '
                         f'{DOWNLOADS}\\node-vX.Y.Z\\ 아래에 압축을 풀고 다시 실행하세요.')
    _, (node, npm, license_file), version = max(found)
    return node, npm, license_file, version


def _rename_when_unlocked(source, target, attempts=20, wait=1.5):
    """Windows antivirus briefly locks a freshly written node.exe; renaming its folder then fails
    with WinError 5. Retry instead of failing the whole preparation (the move stays atomic)."""
    for attempt in range(attempts):
        try:
            source.rename(target); return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(wait)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=ROOT / 'assets/kordoc',
                        help='where the finished bundle is moved (same drive); only used for that final move')
    args = parser.parse_args()
    if args.destination.exists():
        parser.error('기존 자원을 덮어쓰지 않습니다. 별도 목적지에서 검증한 뒤 교체하세요.')
    locked = json.loads((ROOT / 'packaging/kordoc/package.json').read_text(encoding='utf-8'))
    if locked.get('dependencies', {}).get('kordoc') != VERSION:
        parser.error('준비 버전과 의존성 잠금이 다릅니다.')
    node, npm_cli, node_license, node_version = find_node()
    print(f'Node {node_version}: {node.parent}', flush=True)
    work = ROOT / '.runtime'
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='kordoc-build-', dir=work) as temporary:
        bundle = Path(temporary) / 'bundle'; bundle.mkdir()
        for name in ('package.json', 'package-lock.json'):
            shutil.copy2(ROOT / 'packaging/kordoc' / name, bundle / name)
        # An explicit environment: the checked Node first on PATH, plus only what npm needs (profile, proxy).
        keep = ('SystemRoot', 'ComSpec', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOMEDRIVE', 'HOMEPATH', 'HOME',
                'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy')
        env = {k: os.environ[k] for k in keep if k in os.environ}
        env.update(PATH=str(node.parent) + os.pathsep + os.environ.get('SystemRoot', r'C:\Windows'),
                   TEMP=temporary, TMP=temporary, npm_config_cache=str(Path(temporary) / 'npm-cache'))
        subprocess.run([str(node), str(npm_cli), 'ci', '--prefix', str(bundle),
                        '--ignore-scripts', '--omit=optional', '--no-audit', '--no-fund'],
                       env=env, check=True, timeout=240)
        shutil.copy2(node, bundle / ('node.exe' if os.name == 'nt' else 'node'))
        shutil.copy2(node_license, bundle / 'NODE-LICENSE.txt')
        files = {str(p.relative_to(bundle)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in bundle.rglob('*') if p.is_file() and not p.is_symlink()}
        (bundle / 'manifest.json').write_text(json.dumps({'version': VERSION, 'node_version': node_version,
            'system': platform.system(), 'machine': platform.machine(), 'ocr': False, 'offline': True,
            'files_sha256': files}, indent=2))
        args.destination.parent.mkdir(parents=True, exist_ok=True)
        _rename_when_unlocked(bundle, args.destination)
    print(f'Prepared kordoc {VERSION} · Node {node_version} · {platform.system()}/{platform.machine()} · OCR disabled')


if __name__ == '__main__':
    main()
