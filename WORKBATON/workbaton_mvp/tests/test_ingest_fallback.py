"""Synthetic files: parser problems must not abort unrelated uploads."""
import io,os,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from engine import extract
from kordoc_reader import configuration
from local_folder import sync_local_upload
from assistant_core import load_knowledge


def hwpx():
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        z.writestr('Contents/section0.xml','<sec><p><t>교육 자료 제출 마감을 확인합니다.</t></p></sec>')
    return data.getvalue()


class IngestFallbackTests(unittest.TestCase):
    def test_foreign_or_invalid_manifest_in_auto_falls_back_with_warning(self):
        for manifest in ('{"system":"not-this-system","machine":"wrong"}', '{broken', 'null'):
            with self.subTest(manifest=manifest),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);bundle=root/'assets/kordoc';bundle.mkdir(parents=True)
                (bundle/'manifest.json').write_text(manifest)
                with patch('sys._MEIPASS',str(root),create=True),patch.dict(os.environ,{'BRIDGE_HANGUL_READER':'auto','BRIDGE_KORDOC_NODE':'','BRIDGE_KORDOC_PACKAGE':''}):
                    self.assertIsNone(configuration())
                    ev,logs=extract([('교육.hwpx',hwpx()),('정상.txt','정상 업무자료 내용입니다.'.encode())])
                    self.assertEqual(len(ev),2,logs)
                    self.assertTrue(any(line.startswith('경고:') and '기본' in line for line in logs),logs)
                    self.assertTrue(any('대체' in e.location for e in ev if e.filename.endswith('.hwpx')))
                    result=sync_local_upload([('교육.hwpx',hwpx()),('정상.txt','정상 업무자료 내용입니다.'.encode())],'혼합',root/'state.sqlite3')
                    self.assertEqual(result['changed'],2,result)
                    self.assertTrue(result['warnings'])

    def test_parser_failure_in_auto_retries_basic_but_strict_mode_does_not(self):
        with patch('kordoc_reader.enabled_for',return_value=True),patch('kordoc_reader.read_kordoc',side_effect=ValueError('시험 파서 실패')):
            with patch.dict(os.environ,{'BRIDGE_HANGUL_READER':'auto'}):
                ev,logs=extract([('교육.hwpx',hwpx())])
                self.assertEqual(len(ev),1,logs)
                self.assertTrue(any(line.startswith('경고:') for line in logs))
            with patch.dict(os.environ,{'BRIDGE_HANGUL_READER':'kordoc'}):
                ev,logs=extract([('교육.hwpx',hwpx())])
                self.assertEqual(ev,[])
                self.assertTrue(any(line.startswith('오류:') for line in logs))

    def test_one_fingerprint_error_is_isolated_and_keeps_previous_knowledge(self):
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'state.sqlite3'
            sync_local_upload([('a.txt','기존 보관 업무 내용입니다.'.encode())],'자료',db)
            with patch('local_folder.content_fingerprint',side_effect=[ValueError('시험 오류'),'new-digest']):
                result=sync_local_upload([('a.txt',b'changed'),('b.txt','다음 파일의 업무 내용입니다.'.encode())],'자료',db)
            self.assertEqual(result['changed'],1)
            self.assertEqual(len(result['errors']),1)
            stored=load_knowledge(db)
            self.assertEqual(len(stored),2)
            self.assertTrue(any('기존 보관' in e.text for e in stored))

    def test_folder_surfaces_warning_when_basic_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'BRIDGE_HANGUL_READER':'auto'}):
            with patch('kordoc_reader.enabled_for',return_value=True),patch('kordoc_reader.read_kordoc',side_effect=ValueError('시험 파서 실패')):
                result=sync_local_upload([('교육.hwpx',hwpx()),('정상.txt','정상 업무자료 내용입니다.'.encode())],'자료',Path(folder)/'state.sqlite3')
            self.assertEqual(result['changed'],2)
            self.assertEqual(result['errors'],[])
            self.assertTrue(result['warnings'])
