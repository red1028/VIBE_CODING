"""Static release checks catch a bundle without the Windows HWPX engine or mock data."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from verify_distribution import verify  # noqa: E402
import node_policy  # noqa: E402

MODEL = b'GGUF fake model bytes'
NODE = b'fake node.exe bytes'


def build(root, kordoc_system='Windows', with_kordoc=True, with_mock=True,
          node_version='v24.22.2', node_hash=None):
    res = root / '_internal'
    files = ['WorkBaton.exe', 'licenses/PYTHON-LICENSE.txt', 'THIRD_PARTY_PACKAGES.json', 'README.md', 'THIRD_PARTY_NOTICES.md']
    files += ['_internal/' + p for p in (
        'app/main.py', 'app/local_ai.py', 'app/file_index.py', 'app/file_search_ui.py', 'app/folder_picker.py',
        'app/index_jobs.py', 'app/resident_ai.py', 'app/engine_worker.py', 'app/ui.css', 'app/product.css',
        'streamlit/static/index.html', '.streamlit/config.toml', 'assets/ocr/tessdata/kor.traineddata',
        'assets/ocr/tessdata/eng.traineddata', 'assets/ai/LICENSE-model.txt', 'assets/ai/LICENSE-llama.txt',
        'assets/ai/MODEL-CARD.md', 'assets/ai/MODEL-NOTICE.txt', 'app/kordoc_bridge.mjs', 'app/kordoc_writer.mjs',
        'app/handover_export.py', 'app/user_manual.md', 'python312.dll')]
    if with_kordoc:
        files += ['_internal/assets/kordoc/node.exe', '_internal/assets/kordoc/node_modules/kordoc/dist/index.js']
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text('x')
    if with_kordoc:
        (res / 'assets/kordoc/node.exe').write_bytes(NODE)
        (res / 'assets/kordoc/manifest.json').write_text(json.dumps({
            'system': kordoc_system, 'node_version': node_version,
            'files_sha256': {'node.exe': node_hash or hashlib.sha256(NODE).hexdigest()}}))
    (res / 'assets/ai').mkdir(parents=True, exist_ok=True)
    (res / 'assets/ai/manifest.json').write_text(json.dumps({'engine_version': 'b1', 'model': {
        'filename': 'm.gguf', 'sha256': hashlib.sha256(MODEL).hexdigest()}}))
    engine = root / 'vendor/llama/windows-x64-b1'
    engine.mkdir(parents=True)
    (engine / 'llama-cli.exe').write_text('x'); (engine / 'llama-server.exe').write_text('x')
    (root / 'models').mkdir(); (root / 'models/여기에_AI_모델_넣기.txt').write_text('x')   # model not shipped
    if with_mock:
        (root / '모의데이터').mkdir()
        for i in range(9):
            (root / '모의데이터' / f'{i}.txt').write_text('x')


class ReleaseCheckTests(unittest.TestCase):
    def check(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp), **kwargs)
            verify(Path(tmp))

    def test_complete_bundle_passes(self):
        self.check()

    def test_missing_kordoc_fails(self):
        with self.assertRaisesRegex(RuntimeError, 'kordoc'):
            self.check(with_kordoc=False)

    def test_mac_kordoc_bundle_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'not Windows'):
            self.check(kordoc_system='Darwin')

    def test_missing_mock_data_fails(self):
        with self.assertRaisesRegex(RuntimeError, 'mock data'):
            self.check(with_mock=False)

    def test_vulnerable_node_in_bundle_is_rejected(self):
        # v22.18.0 (Jul 2025) predates the 2026 security releases.
        with self.assertRaisesRegex(RuntimeError, 'security policy'):
            self.check(node_version='v22.18.0')

    def test_bundle_without_recorded_node_version_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'security policy'):
            self.check(node_version=None)

    def test_package_without_model_passes_but_unknown_model_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp))
            verify(Path(tmp))                                               # no model: fine
            (Path(tmp) / 'models/m.gguf').write_bytes(MODEL)                # the pinned file: fine
            verify(Path(tmp))
            (Path(tmp) / 'models/other.gguf').write_bytes(b'GGUF other')    # anything else: refused
            with self.assertRaisesRegex(RuntimeError, 'model file'):
                verify(Path(tmp))

    def test_swapped_node_binary_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'hash'):
            self.check(node_hash='0' * 64)


class NodePolicyTests(unittest.TestCase):
    def test_patched_versions_pass(self):
        for version in ('v22.23.4', 'v24.22.1', 'v24.22.2', '26.12.1', 'v24.30.0'):
            self.assertTrue(node_policy.check(version), version)

    def test_unpatched_versions_fail(self):
        for version in ('v22.18.0', 'v22.23.3', 'v24.22.0', 'v24.0.0', 'v26.12.0'):
            with self.assertRaisesRegex(ValueError, '취약점', msg=version):
                node_policy.check(version)

    def test_eol_odd_and_unreviewed_lines_fail(self):
        for version in ('v20.99.0', 'v18.20.0', 'v23.11.0', 'v25.9.0', 'v28.0.0'):
            with self.assertRaisesRegex(ValueError, '허용 계열', msg=version):
                node_policy.check(version)

    def test_malformed_version_fails(self):
        for version in (None, '', 'latest', 'v24.22'):
            with self.assertRaises(ValueError, msg=repr(version)):
                node_policy.check(version)


if __name__ == '__main__':
    unittest.main()
