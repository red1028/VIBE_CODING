"""Codex review 2026-11-08: incomplete scans, duplicate inputs and upload limits (synthetic data)."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import source_manager  # noqa: E402
from source_manager import sync  # noqa: E402
from assistant_core import load_knowledge  # noqa: E402
from engine import extract, draft  # noqa: E402
from handover_package import build_package, load_package  # noqa: E402

DOC_A = '2026년 11월 20일까지 연간 업무 계획을 총무과에 제출한다.'.encode('utf-8')
DOC_B = '매월 10일까지 예산 집행 실적을 회계과에 보고한다.'.encode('utf-8')


def zipped(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


class IncompleteScanTests(unittest.TestCase):
    """1. A partial scan must never be read as 'the other files were deleted'."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / 'documents'; self.root.mkdir()
        self.db = base / 'db.sqlite3'
        self.env = patch.dict(os.environ, {'BRIDGE_ALLOWED_ROOTS': str(base)})
        self.env.start()
        (self.root / 'a.txt').write_bytes(DOC_A)
        (self.root / 'b.txt').write_bytes(DOC_B)
        self.assertEqual(sync(self.root, self.db)['changed'], 2)
        self.before = len(load_knowledge(self.db))

    def tearDown(self):
        self.env.stop(); self.tmp.cleanup()

    def test_file_count_limit_keeps_existing_knowledge(self):
        with patch.object(source_manager, 'MAX_FILES', 1):
            result = sync(self.root, self.db)
        self.assertEqual(result['removed'], 0)
        self.assertFalse(result['complete'])
        self.assertEqual(len(load_knowledge(self.db)), self.before)
        self.assertTrue(any('삭제' in w for w in result['warnings']), result['warnings'])

    def test_size_limit_keeps_the_file_that_still_exists(self):
        with patch.object(source_manager, 'MAX_FILE_BYTES', len(DOC_B) - 1):
            result = sync(self.root, self.db)
        self.assertEqual(result['removed'], 0)
        self.assertEqual(len(load_knowledge(self.db)), self.before)

    def test_unreadable_file_is_kept(self):
        real_stat = Path.stat
        def failing(path, *args, **kwargs):
            if path.name == 'b.txt':
                raise PermissionError('access denied')
            return real_stat(path, *args, **kwargs)
        with patch.object(Path, 'stat', failing):
            result = sync(self.root, self.db)
        self.assertEqual(result['removed'], 0)
        self.assertEqual(len(load_knowledge(self.db)), self.before)

    def test_unreadable_subfolder_marks_scan_incomplete(self):
        real_walk = os.walk
        def walk_with_error(top, onerror=None, **kwargs):
            if onerror:
                onerror(PermissionError(13, 'access denied', str(Path(top) / 'locked')))
            yield from real_walk(top, onerror=onerror, **kwargs)
        with patch.object(source_manager.os, 'walk', walk_with_error):
            result = sync(self.root, self.db)
        self.assertFalse(result['complete'])

    def test_complete_scan_still_removes_really_deleted_files(self):
        (self.root / 'b.txt').unlink()
        result = sync(self.root, self.db)
        self.assertTrue(result['complete'])
        self.assertEqual(result['removed'], 1)


class DuplicateInputTests(unittest.TestCase):
    """2. The same file given twice (alone and inside a ZIP) must still export a re-importable package."""

    def test_same_file_alone_and_in_zip_is_read_once(self):
        from local_folder import collect_uploads
        files, excluded = collect_uploads([('a.txt', DOC_A), ('bundle.zip', zipped([('a.txt', DOC_A), ('b.txt', DOC_B)]))])
        self.assertEqual(sorted(name for name, _ in files), ['a.txt', 'b.txt'])
        self.assertTrue(any('같은 내용' in reason for _, reason in excluded), excluded)

    def test_same_name_different_content_keeps_both_with_zip_prefix(self):
        from local_folder import collect_uploads
        other = '12월 5일까지 교육 결과를 보고한다.'.encode('utf-8')
        files, _ = collect_uploads([('a.txt', DOC_A), ('bundle.zip', zipped([('a.txt', other)]))])
        self.assertEqual(sorted(name for name, _ in files), ['a.txt', 'bundle.zip/a.txt'])

    def test_extract_never_returns_the_same_evidence_id_twice(self):
        evidences, log = extract([('a.txt', DOC_A), ('a.txt', DOC_A)])
        ids = [e.id for e in evidences]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(any('중복' in line for line in log), log)

    def test_exported_package_reimports_with_sources(self):
        evidences, _ = extract([('a.txt', DOC_A), ('a.txt', DOC_A), ('b.txt', DOC_B)])
        package = build_package(draft(evidences), evidences, None, False, [], [])
        loaded = load_package(json.dumps(package, ensure_ascii=False).encode('utf-8'))
        self.assertEqual([(e.id, e.filename, e.location, e.text) for e in loaded['evidences']],
                         [(e.id, e.filename, e.location, e.text) for e in evidences])

    def test_package_exported_before_the_fix_still_imports(self):
        """Older exports may hold the same evidence twice; identical copies are merged, conflicts rejected."""
        evidences, _ = extract([('a.txt', DOC_A)])
        package = build_package(draft(evidences), evidences, None, False, [], [])
        package['evidences'].append(dict(package['evidences'][0]))
        loaded = load_package(json.dumps(package, ensure_ascii=False).encode('utf-8'))
        self.assertEqual(len(loaded['evidences']), len(evidences))
        package['evidences'][-1]['text'] = '다른 내용'
        with self.assertRaisesRegex(ValueError, '같은 근거 번호'):
            load_package(json.dumps(package, ensure_ascii=False).encode('utf-8'))


class UploadLimitTests(unittest.TestCase):
    """4. Individual files and ZIPs follow the same limits as folder upload, with reasons shown."""

    def test_per_file_size_limit_inside_zip_is_reported(self):
        from local_folder import collect_uploads
        with patch('local_folder.MAX_FILE_BYTES', 10):
            files, excluded = collect_uploads([('bundle.zip', zipped([('big.txt', DOC_A)]))])
        self.assertEqual(files, [])
        self.assertTrue(any('big.txt' in name and '크기' in reason for name, reason in excluded), excluded)

    def test_per_file_size_limit_for_individual_file(self):
        from local_folder import collect_uploads
        with patch('local_folder.MAX_FILE_BYTES', 10):
            files, excluded = collect_uploads([('big.txt', DOC_A)])
        self.assertEqual(files, [])
        self.assertTrue(excluded)

    def test_file_count_limit(self):
        from local_folder import collect_uploads
        entries = [(f'{i}.txt', f'{i}번 문서 내용입니다.'.encode('utf-8')) for i in range(5)]
        with patch('local_folder.MAX_FILES', 3):
            files, excluded = collect_uploads([('bundle.zip', zipped(entries))])
        self.assertEqual(len(files), 3)
        self.assertTrue(any('개수' in reason for _, reason in excluded), excluded)

    def test_total_size_limit_stops_reading_more(self):
        from local_folder import collect_uploads
        entries = [(f'{i}.txt', (f'{i}' * 40).encode()) for i in range(5)]
        with patch('local_folder.MAX_TOTAL_BYTES', 100):
            files, excluded = collect_uploads([('bundle.zip', zipped(entries))])
        self.assertLessEqual(sum(len(d) for _, d in files), 100)
        self.assertTrue(any('전체' in reason for _, reason in excluded), excluded)

    def test_broken_zip_and_unsupported_entries_are_reported(self):
        from local_folder import collect_uploads
        files, excluded = collect_uploads([('broken.zip', b'not a zip'), ('bundle.zip', zipped([('photo.jpg', b'x'), ('a.txt', DOC_A)]))])
        self.assertEqual([name for name, _ in files], ['a.txt'])
        reasons = ' '.join(reason for _, reason in excluded)
        self.assertIn('압축', reasons); self.assertIn('형식', reasons)


if __name__ == '__main__':
    unittest.main()
