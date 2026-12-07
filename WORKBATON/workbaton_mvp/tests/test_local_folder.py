import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from local_folder import validate_uploaded_files, sync_local_upload, local_upload_status
from assistant_core import load_knowledge

class LocalUploadTests(unittest.TestCase):
    def test_nested_folder_and_incremental(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'app.db'
            files=[('전임자/2025/계획.txt','보고서 제출 일정은 11월 20일입니다.\n담당자는 데이터팀입니다.'.encode()),('전임자/2026/메모.txt','업무절차 검토 후 승인합니다.'.encode())]
            a=sync_local_upload(files,'데모',db)
            self.assertEqual(a['changed'],2)
            self.assertTrue(load_knowledge(db))
            b=sync_local_upload(files,'데모',db)
            self.assertEqual(b['changed'],0)
            self.assertEqual(b['unchanged'],2)
            files[0]=('전임자/2025/계획.txt','보고서 제출 일정은 12월 20일입니다.'.encode())
            c=sync_local_upload(files,'데모',db)
            self.assertEqual(c['changed'],1)
            self.assertEqual(len(local_upload_status(db)),1)
    def test_handover_uses_only_the_folder_chosen_this_time(self):
        """A PC that once stored another job's folder must not leak it into a new handover."""
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'app.db'
            sync_local_upload([('예산/작년.txt','작년 예산 마감은 2025-03-10입니다.'.encode())],'예산 업무',db)
            fresh=sync_local_upload([('교육/계획.txt','교육 마감은 2026-11-20입니다.'.encode())],'교육 업무',db)
            chosen={e.filename for e in load_knowledge(db) if e.id in set(fresh['evidence_ids'])}
            self.assertEqual(chosen,{'교육 업무/교육/계획.txt'})
            again=sync_local_upload([('교육/계획.txt','교육 마감은 2026-11-20입니다.'.encode())],'교육 업무',db)
            self.assertEqual((again['unchanged'],len(again['evidence_ids'])),(1,1))   # unchanged files still count
    def test_bad_paths(self):
        for name in ('../../private.txt','/etc/passwd.txt','foo/../bar.txt','C:/secret.txt'):
            with self.assertRaises(ValueError):validate_uploaded_files([(name,b'test')])

if __name__=='__main__':unittest.main()
