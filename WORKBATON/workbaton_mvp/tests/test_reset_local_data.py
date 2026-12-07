import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reset_local_data import reset_data, connect, connect_index


class TestResetData(unittest.TestCase):
    def test_backup_preserves_data_and_original_documents(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            original = directory / 'original.md'
            original.write_text('업무 원본 보존', encoding='utf-8')
            con = connect(directory / 'bridge.sqlite3')
            con.execute("INSERT INTO handover(id,body,evidence_json,approved,saved_at) VALUES(1,'초안','[]',0,'2026-11-06')")
            con.commit()
            con.close()
            con = connect_index(directory / 'file_index.sqlite3')
            con.execute("INSERT INTO pc_roots(path) VALUES('test-root')")
            con.commit()
            con.close()
            backup, counts = reset_data(directory)
            self.assertTrue(all(value == 0 for group in counts.values() for value in group.values()))
            for name, table in [('bridge.sqlite3', 'handover'), ('file_index.sqlite3', 'pc_roots')]:
                with closing(sqlite3.connect(backup / name)) as old:
                    self.assertEqual(old.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 1)
            self.assertEqual(original.read_text(encoding='utf-8'), '업무 원본 보존')
            second, counts = reset_data(directory)
            self.assertNotEqual(second, backup)
            self.assertTrue(all(value == 0 for group in counts.values() for value in group.values()))

    def test_refuses_symlink_database(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            target = directory / 'original.txt'
            target.write_text('preserve')
            try:
                (directory / 'bridge.sqlite3').symlink_to(target)
            except OSError:
                self.skipTest('symlink privilege unavailable')
            with self.assertRaises(ValueError):
                reset_data(directory)
            self.assertEqual(target.read_text(), 'preserve')


if __name__ == '__main__':
    unittest.main()
