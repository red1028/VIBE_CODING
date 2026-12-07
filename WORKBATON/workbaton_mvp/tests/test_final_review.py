"""Codex final review 2026-11-09, items 2-7 (synthetic data, 127.0.0.1 only)."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import Evidence, extract  # noqa: E402


class TempData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(self.base / 'data' / 'bridge.sqlite3'),
                                      'BRIDGE_ALLOWED_ROOTS': str(self.base)})
        env.start(); self.addCleanup(env.stop)
        os.environ.pop('BRIDGE_LOCAL_MODEL', None)


class SameNamedFoldersTests(TempData):
    """2. Two source folders ending in the same name must not share or delete each other's evidence."""

    def folders(self):
        from source_manager import sync
        a, b = self.base / 'dept-a' / 'materials', self.base / 'dept-b' / 'materials'
        for d in (a, b):
            d.mkdir(parents=True); (d / 'report.txt').write_text('11월 20일까지 연간 업무 계획을 제출한다.', encoding='utf-8')
        return a, b, sync(a), sync(b)

    def test_ids_are_unique_per_folder(self):
        _, _, ra, rb = self.folders()
        self.assertFalse(set(ra['evidence_ids']) & set(rb['evidence_ids']))

    def test_deleting_in_one_folder_keeps_the_other(self):
        from source_manager import sync
        from assistant_core import load_knowledge
        a, _, _, rb = self.folders()
        (a / 'report.txt').unlink(); sync(a)
        self.assertTrue(set(rb['evidence_ids']) <= {e.id for e in load_knowledge()})

    def test_missing_stored_evidence_is_rebuilt_on_next_sync(self):
        """Repairs databases already damaged by the old shared IDs: 'unchanged' must not hide lost rows."""
        from source_manager import sync
        from assistant_core import connect, load_knowledge
        _, b, _, rb = self.folders()
        con = connect(); con.execute('DELETE FROM knowledge'); con.commit(); con.close()
        again = sync(b)
        self.assertEqual(again['changed'], 1)
        self.assertTrue(set(again['evidence_ids']) <= {e.id for e in load_knowledge()})


class FileNamePrivacyTests(unittest.TestCase):
    """3. Personal information in a file name is masked on screen labels and in the summary download."""

    def test_summary_download_masks_file_names(self):
        from handover_brief import build_brief, brief_markdown
        from brief_ui import summary_download
        ev, _ = extract([('연락처_010-1234-5678_보고.txt', '11월 20일까지 회계과에 보고서를 제출한다.'.encode('utf-8'))])
        text = summary_download(build_brief(ev, today=date(2026, 11, 9)), ev)
        self.assertNotIn('010-1234-5678', text)
        self.assertIn('보고.txt', text)

    def test_screen_source_labels_mask_file_names(self):
        import source_refs
        e = Evidence('E-aaaaaaaaaaaa', '김가상_010-1234-5678.txt', '1행', '내용', '기타')
        self.assertNotIn('010-1234-5678', source_refs.where(e))
        self.assertNotIn('010-1234-5678', source_refs.label(e, {e.id: 1}))


class DownloadCutTests(TempData):
    """4. A connection cut while receiving must end the job in a retryable state."""

    def test_cut_connection_is_an_error_not_running(self):
        import model_store
        payload = b'GGUF' + b'x' * 300_000

        class Cut(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.send_header('Content-Length', str(len(payload))); self.end_headers()
                self.wfile.write(payload[:50_000]); self.wfile.flush(); self.connection.close()

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Cut)
        threading.Thread(target=server.serve_forever, daemon=True).start(); self.addCleanup(server.shutdown)
        entry = dict(filename='cut.gguf', size=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                     url=f'http://127.0.0.1:{server.server_port}/m', label='cut', key='cut', default=False)
        model_store._JOBS.pop('cut', None)
        model_store._update('cut', state='running', cancel=False)
        model_store._download('cut', entry)
        job = model_store.job_status('cut')
        self.assertEqual(job['state'], 'error', job)
        self.assertIn('이어서', job['message'])
        self.assertTrue((model_store.user_models_dir() / 'cut.gguf.part').exists())   # kept for resuming


class PackageLimitTests(unittest.TestCase):
    """5. What the app exports, it can import; what it cannot import, it does not export."""

    def test_large_package_round_trips(self):
        from handover_package import build_package, load_package
        many = [Evidence(f'E-{i:012x}', 'big.txt', f'{i}행', f'내용 {i}', '기타') for i in range(20_001)]
        data = json.dumps(build_package('# 본문', many, None, False, [], []), ensure_ascii=False).encode()
        self.assertEqual(len(load_package(data)['evidences']), 20_001)

    def test_export_refuses_beyond_the_import_limit(self):
        import handover_package
        with patch.object(handover_package, 'MAX_EVIDENCES', 3):
            many = [Evidence(f'E-{i:012x}', 'a.txt', f'{i}행', 'x', '기타') for i in range(4)]
            with self.assertRaisesRegex(ValueError, '[가-힣]'):
                handover_package.build_package('# 본문', many, None, False, [], [])


class ModelCandidateTests(TempData):
    """6. A bad copy in one folder must not hide a good copy in the other."""

    def test_good_copy_in_app_folder_is_used(self):
        import model_store
        good = b'GGUF' + b'g' * 1000
        app_dir = self.base / 'app'; (app_dir / 'models').mkdir(parents=True)
        (app_dir / 'models' / 'q.gguf').write_bytes(good)
        model_store.user_models_dir().mkdir(parents=True, exist_ok=True)
        (model_store.user_models_dir() / 'q.gguf').write_bytes(b'GGUF' + b'b' * 1000)
        q = dict(filename='q.gguf', size=len(good), sha256=hashlib.sha256(good).hexdigest(), url='https://x/q.gguf',
                 label='q', key='qwen', default=True)
        with patch.object(model_store, '_product_root', return_value=app_dir), \
                patch.object(model_store, 'catalog', return_value={'qwen': q}):
            item = next(i for i in model_store.scan() if i['key'] == 'qwen')
            self.assertEqual(item['state'], 'ready')
            self.assertEqual(item['path'], app_dir / 'models' / 'q.gguf')
            self.assertEqual([p.parent for p in item['bad_copies']], [model_store.user_models_dir()])


class YearlyPastYearTests(unittest.TestCase):
    """7. '매년' with an explicit past year: calendar, summary and exported document agree."""

    def test_yearly_item_uses_this_years_date_everywhere(self):
        from handover_brief import build_brief
        from handover_export import official_markdown
        ev, _ = extract([('일정.txt', '매년 2025-11-20까지 연간 보고서를 제출한다.'.encode('utf-8'))])
        brief = build_brief(ev, today=date(2026, 11, 9))
        item = brief['months'][11][0]
        self.assertEqual(item['due'], '2026-11-20')
        self.assertIn('2025', item['basis'])                                 # the original date stays visible
        doc = official_markdown('- 내용', ev, today=date(2026, 11, 9))
        self.assertIn('2026. 11. 20.', doc)
        self.assertNotIn('이전 일정', doc)                                    # not filed as a past item


if __name__ == '__main__':
    unittest.main()
