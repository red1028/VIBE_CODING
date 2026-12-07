"""Static acceptance checks for a prepared Windows bundle, before offline-PC testing."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import node_policy  # noqa: E402


def _sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify(root):
    resources = root / '_internal'
    required = [root / 'WorkBaton.exe', resources / 'app/main.py', resources / 'app/local_ai.py',
                resources / 'app/file_index.py', resources / 'app/file_search_ui.py',
                resources / 'app/folder_picker.py', resources / 'app/index_jobs.py',
                resources / 'app/resident_ai.py', resources / 'app/engine_worker.py',
                resources / 'app/ui.css', resources / 'app/product.css',
                resources / 'streamlit/static/index.html', resources / '.streamlit/config.toml',
                resources / 'assets/ocr/tessdata/kor.traineddata',
                resources / 'assets/ocr/tessdata/eng.traineddata',
                resources / 'assets/ai/LICENSE-model.txt', resources / 'assets/ai/LICENSE-llama.txt',
                resources / 'assets/ai/MODEL-CARD.md', resources / 'assets/ai/MODEL-NOTICE.txt',
                root / 'licenses/PYTHON-LICENSE.txt', root / 'THIRD_PARTY_PACKAGES.json',
                # HWPX reading/writing, manual and export (v0.5): absent kordoc silently disables HWPX export.
                resources / 'app/kordoc_bridge.mjs', resources / 'app/kordoc_writer.mjs',
                resources / 'app/handover_export.py', resources / 'app/user_manual.md',
                resources / 'assets/kordoc/node.exe', resources / 'assets/kordoc/manifest.json',
                resources / 'assets/kordoc/node_modules/kordoc/dist/index.js',
                root / 'README.md', root / 'THIRD_PARTY_NOTICES.md']
    for path in required:
        if not path.is_file():
            raise RuntimeError(f'Missing bundle resource: {path.relative_to(root)}')
    kordoc = json.loads((resources / 'assets/kordoc/manifest.json').read_text(encoding='utf-8'))
    if kordoc.get('system') != 'Windows':
        raise RuntimeError(f"kordoc bundle is for {kordoc.get('system')}, not Windows: rerun scripts/prepare_kordoc.py on this PC")
    # The shipped node.exe must be a patched Node and exactly the binary whose version was recorded.
    try:
        node_policy.check(kordoc.get('node_version'))
    except ValueError as error:
        raise RuntimeError(f'Bundled Node rejected by security policy: {error}') from None
    if _sha256(resources / 'assets/kordoc/node.exe') != kordoc.get('files_sha256', {}).get('node.exe'):
        raise RuntimeError('Bundled Node hash does not match kordoc manifest: rerun scripts/prepare_kordoc.py')
    if not (root / '모의데이터').is_dir() or sum(1 for p in (root / '모의데이터').rglob('*') if p.is_file()) < 9:
        raise RuntimeError('Synthetic mock data folder is missing or incomplete')
    if not list(resources.glob('python3*.dll')):
        raise RuntimeError('Bundled Python runtime DLL is missing')
    manifest = json.loads((resources / 'assets/ai/manifest.json').read_text(encoding='utf-8'))
    engine = root / 'vendor/llama' / ('windows-x64-' + manifest['engine_version'])
    if not list(engine.rglob('llama-cli.exe')):
        raise RuntimeError('Bundled Windows CPU inference engine is missing')
    if not list(engine.rglob('llama-server.exe')):
        raise RuntimeError('Bundled resident CPU inference engine is missing')
    for path in root.rglob('*'):
        if path.is_file() and (path.suffix in ('.sqlite3', '.db', '.log') or path.name == '.env'):
            raise RuntimeError(f'User data/log found in distributable: {path.relative_to(root)}')
    # The model is not shipped (repository size); users get it in the app or copy it in from USB.
    if not (root / 'models' / '여기에_AI_모델_넣기.txt').is_file():
        raise RuntimeError('models/ folder with the model instructions is missing')
    pinned = {m['filename']: m['sha256'] for m in [manifest['model'], *manifest.get('optional_models', {}).values()]}
    for model in (root / 'models').glob('*.gguf'):
        if pinned.get(model.name) != _sha256(model):
            raise RuntimeError(f'Unexpected or modified model file in the package: {model.name}')
    print('Static bundle checks passed. Still test actual startup, OCR, AI and update on clean offline Windows.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    verify(parser.parse_args().bundle.resolve())
