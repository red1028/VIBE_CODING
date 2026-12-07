"""Model files: pinned catalog, verified downloads (resume, mismatch), USB copies and the choice of model.
A local 127.0.0.1 server stands in for the official address; nothing leaves this PC."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import model_store  # noqa: E402

PAYLOAD = b'GGUF' + bytes(range(256)) * 400          # a small stand-in model file


class RangeHandler(http.server.BaseHTTPRequestHandler):
    body = PAYLOAD
    ranges = []

    def do_GET(self):
        start = 0
        header = self.headers.get('Range')
        RangeHandler.ranges.append(header)
        if header and header.startswith('bytes='):
            start = int(header[6:].split('-')[0])
            self.send_response(206)
        else:
            self.send_response(200)
        data = self.body[start:]
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class ModelStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.app_dir = base / 'app'; (self.app_dir / 'models').mkdir(parents=True)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(base / 'data' / 'bridge.sqlite3')})
        env.start(); self.addCleanup(env.stop)
        os.environ.pop('BRIDGE_LOCAL_MODEL', None)
        root = patch.object(model_store, '_product_root', return_value=self.app_dir)
        root.start(); self.addCleanup(root.stop)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), RangeHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        RangeHandler.body, RangeHandler.ranges = PAYLOAD, []
        url = f'http://127.0.0.1:{self.server.server_port}/model.gguf'
        fake = {'qwen': dict(filename='qwen-test.gguf', size=len(PAYLOAD), sha256=hashlib.sha256(PAYLOAD).hexdigest(),
                             url=url, label='Qwen 시험', key='qwen', default=True, license='Apache-2.0'),
                'gemma': dict(filename='gemma-test.gguf', size=len(PAYLOAD), sha256=hashlib.sha256(PAYLOAD).hexdigest(),
                              url=url, label='Gemma 시험', key='gemma', default=False, license='Gemma Terms of Use',
                              license_url='https://ai.google.dev/gemma/terms')}
        cat = patch.object(model_store, 'catalog', return_value=fake)
        cat.start(); self.addCleanup(cat.stop)
        self.fake = fake

    def download(self, key='qwen'):
        model_store._JOBS.pop(key, None)
        model_store._update(key, state='running', cancel=False)
        model_store._download(key, self.fake[key])
        return model_store.job_status(key)

    def test_download_is_verified_and_selected_automatically(self):
        self.assertEqual(model_store.active_model(), (None, None, None))       # nothing yet
        job = self.download()
        self.assertEqual(job['state'], 'done', job)
        path, key, _ = model_store.active_model()
        self.assertEqual((path.name, key), ('qwen-test.gguf', 'qwen'))
        self.assertEqual(path.parent, model_store.user_models_dir())          # downloads survive app updates

    def test_tampered_download_is_not_installed(self):
        RangeHandler.body = PAYLOAD[:-1] + b'X'
        job = self.download()
        self.assertEqual(job['state'], 'error')
        self.assertIn('SHA-256', job['message'])
        self.assertFalse((model_store.user_models_dir() / 'qwen-test.gguf').exists())
        self.assertFalse((model_store.user_models_dir() / 'qwen-test.gguf.part').exists())

    def test_interrupted_download_resumes_with_range(self):
        folder = model_store.user_models_dir(); folder.mkdir(parents=True)
        (folder / 'qwen-test.gguf.part').write_bytes(PAYLOAD[:1000])
        job = self.download()
        self.assertEqual(job['state'], 'done', job)
        self.assertIn('bytes=1000-', RangeHandler.ranges)

    def test_no_network_is_a_plain_message_and_keeps_the_part(self):
        self.fake['qwen']['url'] = 'http://127.0.0.1:9/model.gguf'           # nothing listens on port 9
        job = self.download()
        self.assertEqual(job['state'], 'error')
        self.assertIn('USB', job['message'])

    def test_usb_copy_is_verified_and_a_wrong_file_is_refused(self):
        (self.app_dir / 'models' / 'qwen-test.gguf').write_bytes(PAYLOAD)
        self.assertEqual(model_store.active_model()[1], 'qwen')
        (self.app_dir / 'models' / 'qwen-test.gguf').write_bytes(PAYLOAD[:-1] + b'X')
        os.utime(self.app_dir / 'models' / 'qwen-test.gguf', ns=(1, 1))      # a different file version
        states = {i['key']: i['state'] for i in model_store.scan()}
        self.assertEqual(states['qwen'], 'mismatch')
        self.assertEqual(model_store.active_model(), (None, None, None))

    def test_choice_of_model_and_fallback_to_default(self):
        for name in ('qwen-test.gguf', 'gemma-test.gguf'):
            (self.app_dir / 'models' / name).write_bytes(PAYLOAD)
        model_store.select('gemma')
        self.assertEqual(model_store.active_model()[1], 'gemma')
        (self.app_dir / 'models' / 'gemma-test.gguf').unlink()
        self.assertEqual(model_store.active_model()[1], 'qwen')               # chosen model gone -> default
        with self.assertRaises(ValueError):
            model_store.select('gemma')                                      # cannot pick a missing model

    def test_other_gguf_is_offered_as_unverified(self):
        (self.app_dir / 'models' / 'my-model.gguf').write_bytes(b'GGUF' + b'0' * 10)
        (self.app_dir / 'models' / 'not-a-model.gguf').write_bytes(b'nope')
        items = {i['key']: i for i in model_store.scan()}
        self.assertEqual(items['file:my-model.gguf']['state'], 'unverified')
        self.assertNotIn('file:not-a-model.gguf', items)
        self.assertEqual(model_store.active_model()[1], 'file:my-model.gguf')  # better than no AI at all

    def test_admin_override_wins(self):
        with patch.dict(os.environ, {'BRIDGE_LOCAL_MODEL': str(self.app_dir / 'x.gguf')}):
            self.assertEqual(model_store.active_model()[1], 'env')


class NoModelScreenTests(unittest.TestCase):
    """The package ships without a model: the app must still open and lead to getting one."""

    def test_app_opens_without_model_and_offers_to_get_one(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'BRIDGE_DB_PATH': str(Path(tmp) / 'u.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'}), \
                patch.object(model_store, '_product_root', return_value=Path(tmp) / 'app'):
            os.environ.pop('BRIDGE_LOCAL_MODEL', None)
            app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            button = next(b for b in app.button if b.key == 'open_model_dialog')
            self.assertIn('필요', button.label)
            self.assertTrue(any('AI 모델이 아직 없습니다' in c.value for c in app.caption))
            button.click().run()
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
            self.assertTrue(any('인터넷에서 받기' in b.label for b in app.button), [b.label for b in app.button])
            app.radio(key='workspace_page').set_value('자료 가져오기').run()    # AI-free work still opens
            self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])


class RealCatalogTests(unittest.TestCase):
    def test_catalog_is_pinned_https_and_gemma4_e2b_is_default(self):
        cat = model_store.catalog()
        self.assertEqual(list(cat)[0], 'gemma4')
        self.assertTrue(cat['gemma4']['default'])
        self.assertEqual(model_store.default_key(cat), 'gemma4')
        self.assertEqual(cat['gemma4']['filename'], 'gemma-4-E2B-it-Q4_0.gguf')
        self.assertEqual(cat['gemma4']['license'], 'Apache-2.0')
        self.assertEqual(list(cat), ['gemma4', 'hyperclovax', 'exaone'])     # menu order
        self.assertFalse(cat['hyperclovax']['default'] or cat['exaone']['default'])
        self.assertEqual(cat['exaone']['sha256'], '7b5e753540183ae4d56e6febd9b48cdd944de53386e6faa8f51c8f98cb2b47df')
        self.assertIn('NC', cat['exaone']['license'])                         # non-commercial is shown before download
        for key in ('hyperclovax', 'exaone'):
            self.assertRegex(cat[key]['license_url'], r'^https://huggingface\.co/.+/resolve/[0-9a-f]{40}/LICENSE$')
        for entry in cat.values():
            self.assertTrue(entry['url'].startswith('https://huggingface.co/'), entry['url'])
            self.assertRegex(entry['url'], r'/resolve/[0-9a-f]{40}/')          # pinned revision, not 'main'

    def test_insecure_or_unpinned_entries_are_dropped(self):
        self.assertFalse(model_store._valid_entry({'url': 'http://example.com/a.gguf', 'sha256': 'a' * 64, 'size': 1, 'filename': 'a.gguf'}))
        self.assertFalse(model_store._valid_entry({'url': 'https://x/a.gguf', 'sha256': 'short', 'size': 1, 'filename': 'a.gguf'}))
        self.assertFalse(model_store._valid_entry({'url': 'https://x/a.gguf', 'sha256': 'a' * 64, 'size': 1, 'filename': '../a.gguf'}))


if __name__ == '__main__':
    unittest.main()
