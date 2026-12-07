"""Build-time only: fetch pinned official AI artifacts and verify SHA-256.
Never called by the application. Run on a network-enabled build PC, then ship offline.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))


def host_target():
    if platform.system() == 'Windows' and platform.machine().lower() in ('amd64', 'x86_64'):
        return 'windows-x64'
    if platform.system() == 'Darwin':
        return 'macos-arm64' if platform.machine() == 'arm64' else 'macos-x64'
    raise RuntimeError('현재 배포 대상은 Windows x64와 macOS입니다.')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def download(url, destination, expected=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and expected and digest(destination) == expected:
        print('Verified existing:', destination.name, flush=True)
        return
    part = destination.with_suffix(destination.suffix + '.part')
    print('Downloading:', destination.name, flush=True)
    from https_fetch import open_url                  # HTTPS only (no file:// etc.), redirects too
    response = open_url(url, headers={'User-Agent': 'WorkBaton-build/1.0'}, timeout=60)
    try:
        with part.open('wb') as f:
            while chunk := response.read(8 * 1024 * 1024):
                f.write(chunk)
    finally:
        response.close()
    if expected and digest(part) != expected:
        raise RuntimeError(f'{destination.name}: SHA-256 mismatch; unverified artifact was not installed.')
    part.replace(destination)


def extract_engine(archive_path, destination):
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    if str(archive_path).endswith('.tar.gz'):
        with tarfile.open(archive_path) as archive:
            archive.extractall(destination, filter='data')
        return
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            path = destination / member.filename
            if not path.resolve().is_relative_to(root):
                raise RuntimeError('Unsafe archive path')
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                link = archive.read(member).decode('utf-8')
                if not (path.parent / link).resolve().is_relative_to(root):
                    raise RuntimeError('Unsafe archive link')
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_symlink() and os.readlink(path) == link:
                    continue
                if path.exists() or path.is_symlink():
                    raise RuntimeError('Engine target already contains an incompatible file')
                path.symlink_to(link)
            else:
                archive.extract(member, destination)
                if path.is_file() and mode:
                    path.chmod(mode & 0o777)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=['windows-x64', 'macos-x64', 'macos-arm64'])
    args = parser.parse_args()
    manifest = json.loads((ROOT / 'assets/ai/manifest.json').read_text(encoding='utf-8'))
    target = args.target or host_target()
    engine = manifest['engines'][target]
    cache = ROOT / '.runtime/downloads'
    suffix = '.zip' if engine['url'].endswith('.zip') else '.tar.gz'
    archive = cache / f'llama-{manifest["engine_version"]}-{target}{suffix}'
    download(engine['url'], archive, engine['sha256'])
    extract_engine(archive, ROOT / 'vendor/llama' / (target + '-' + manifest['engine_version']))
    model = manifest['model']
    download(model['url'], ROOT / 'models' / model['filename'], model['sha256'])
    licenses = ROOT / 'assets/ai'
    license_url = model.get('license_url') or f'https://huggingface.co/{model["id"]}/resolve/{model["revision"]}/LICENSE'
    download(license_url, licenses / 'LICENSE-model.txt')
    download(f'https://huggingface.co/{model["id"]}/resolve/{model["revision"]}/README.md', licenses / 'MODEL-CARD.md')
    download(f'https://raw.githubusercontent.com/ggml-org/llama.cpp/{manifest["engine_version"]}/LICENSE', licenses / 'LICENSE-llama.txt')
    print('AI artifacts ready. Runtime requires no network.', flush=True)


if __name__ == '__main__':
    main()
