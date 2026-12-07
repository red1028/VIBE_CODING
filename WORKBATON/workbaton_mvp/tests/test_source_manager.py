import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from source_manager import sync,preview,source_status,validate_source
from assistant_core import load_knowledge
class DirectoryTests(unittest.TestCase):
    def test_incremental_and_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'documents';root.mkdir()
            os.environ['BRIDGE_ALLOWED_ROOTS']=str(Path(tmp))
            db=Path(tmp)/'db.sqlite3'
            f=root/'annual.txt';f.write_text('2026년 11월 11일까지 연간 보고서를 제출한다.',encoding='utf-8')
            first=sync(root,db);self.assertEqual(first['changed'],1)
            self.assertGreater(len(load_knowledge(db)),0)
            second=sync(root,db);self.assertEqual(second['unchanged'],1)
            f.write_text('2026년 12월 11일까지 연간 보고서를 제출한다.',encoding='utf-8')
            third=sync(root,db);self.assertEqual(third['changed'],1)
            self.assertNotIn('11월',str(load_knowledge(db)))
            f.unlink()
            fourth=sync(root,db);self.assertEqual(fourth['removed'],1)
            self.assertEqual(len(load_knowledge(db)),0)
    def test_reject_outside_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            allowed=Path(tmp)/'allowed';allowed.mkdir()
            outside=Path(tmp)/'outside';outside.mkdir()
            os.environ['BRIDGE_ALLOWED_ROOTS']=str(allowed)
            with self.assertRaises(ValueError):validate_source(outside)
            link=allowed/'link'
            try:link.symlink_to(outside, target_is_directory=True)
            except OSError:self.skipTest('symlink privilege unavailable')  # Windows without admin/Developer Mode
            with self.assertRaises(ValueError):validate_source(link)
if __name__=='__main__':unittest.main()
