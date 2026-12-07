"""Read-only indexing, FTS consistency, Unicode and stale-source regression tests."""
from pathlib import Path
import sys
import tempfile
import unittest
import unicodedata
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from file_index import (scan_folder,index_contents,search_files,indexed_evidences,
                        files_for_handover,list_roots,forget_root,MAX_FILE_BYTES)


class FileIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve()
        self.root=self.base/'자료';self.root.mkdir()
        self.db=self.base/'search.sqlite3'

    def write(self,name,body):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(body,encoding='utf-8');return path

    def scan(self,**kwargs):return scan_folder(self.root,self.db,**kwargs)

    def test_copies_and_versions_are_marked_for_long_used_pcs(self):
        import os, time
        from file_index import annotate_results, search_files, version_key
        self.assertEqual({version_key(n) for n in ('교육계획(최종).hwp', '교육계획_최최종.hwpx', '교육계획 (1).hwp', '교육계획_v2.docx', '교육계획 사본.hwp')}, {'교육계획'})
        self.assertNotEqual(version_key('2026_교육계획.hwp'), version_key('2025_교육계획.hwp'))
        old = self.write('교육계획.txt', '교육 계획 본문입니다.')
        self.write('백업/교육계획 (1).txt', '교육 계획 본문입니다.')          # identical copy
        new = self.write('교육계획_최종.txt', '교육 계획 최종 본문입니다.')
        past = time.time() - 86400 * 800
        os.utime(old, (past, past))
        self.scan(); self.index()
        rows = {r['name']: r for r in annotate_results(search_files('교육 계획', self.db, match_mode='any'))}
        self.assertEqual(rows['교육계획.txt']['same_content'], 2)
        self.assertEqual(rows['교육계획_최종.txt']['versions'], 3)
        self.assertFalse(rows['교육계획.txt']['newest_version'])
        self.assertTrue(rows['교육계획_최종.txt']['newest_version'] or rows['교육계획 (1).txt']['newest_version'])
        self.assertRegex(rows['교육계획.txt']['modified'], r'^\d{4}-\d{2}-\d{2}$')

    def test_two_letter_terms_rank_files_with_more_terms_first(self):
        import os, time
        both=self.write('오래된_절차.txt','구매 요청 처리 절차는 요청서 등록 후 결재입니다.')
        one=self.write('최근_메일.txt','회신 요청드립니다.')
        old=time.time()-86400*400
        os.utime(both,(old,old))                       # years-old file on a long-used PC
        self.scan();self.index()
        from file_index import search_files
        names=[r['name'] for r in search_files('구매 요청',self.db,match_mode='any')]
        self.assertEqual(names[0],'오래된_절차.txt')
        self.assertIn('최근_메일.txt',names)
        names=[r['name'] for r in search_files('요청',self.db,match_mode='any')]
        self.assertEqual(set(names),{'오래된_절차.txt','최근_메일.txt'})
    def index(self,**kwargs):return index_contents(self.root,self.db,**kwargs)
    def search(self,query,**kwargs):return search_files(query,self.db,**kwargs)

    def test_names_contents_unicode_and_original_protection(self):
        name=unicodedata.normalize('NFD','지난자료/최종보고.txt')
        path=self.write(name,unicodedata.normalize('NFD','운영위원회 참석자 명단과 교육 준비사항입니다.'))
        original=path.read_bytes()
        self.scan()
        self.assertEqual(len(self.search('최종보고',names_only=True)),1)
        self.assertEqual(self.search('운영위원회'),[])
        self.index()
        hits=self.search('운영위원회')
        self.assertEqual(len(hits),1)
        self.assertEqual(self.search('운영위원회',names_only=True),[])
        self.assertEqual(len(self.search('교육')),1)  # Korean two-character fallback.
        evidence=indexed_evidences([hits[0]['id']],self.db)
        self.assertIn('참석자',evidence[0].text)
        self.assertEqual(files_for_handover([hits[0]['id']],self.db),[(str(path),original)])
        self.assertEqual(path.read_bytes(),original)

    def test_incremental_change_delete_and_no_reanalysis_of_unchanged_file(self):
        path=self.write('메모.txt','운영위원회 기존기준 내용입니다.')
        self.scan();self.index()
        with patch('file_index._extract_document',side_effect=AssertionError('unchanged file parsed')):
            self.assertEqual(self.scan()['unchanged'],1)
            self.assertEqual(self.index()['indexed'],0)
        path.write_text('교육계획 변경사항과 최신기준입니다.',encoding='utf-8')
        self.assertEqual(self.scan()['changed'],1)
        self.assertEqual(self.search('기존기준'),[])
        self.index()
        self.assertEqual(len(self.search('최신기준')),1)
        path.unlink()
        self.assertEqual(self.scan()['removed'],1)
        self.assertEqual(self.search('최신기준'),[])

    def test_partial_scan_and_permission_error_never_remove_previous_records(self):
        for i in range(3):self.write(f'보고서{i}.txt','운영위원회 자료')
        self.scan()
        partial=self.scan(max_files=1)
        self.assertFalse(partial['complete'])
        self.assertEqual(list_roots(self.db)[0]['files'],3)
        def inaccessible(root,**kwargs):
            kwargs['onerror'](PermissionError('blocked fixture'))
            return iter([])
        with patch('file_index.os.walk',side_effect=inaccessible):
            self.assertFalse(self.scan()['complete'])
        self.assertEqual(list_roots(self.db)[0]['files'],3)

    def test_symlinks_do_not_expand_scope(self):
        outside=self.base/'바깥';outside.mkdir()
        (outside/'외부문서.txt').write_text('비공개 외부자료',encoding='utf-8')
        try:
            (self.root/'외부연결').symlink_to(outside,target_is_directory=True)
            (self.root/'연결파일.txt').symlink_to(outside/'외부문서.txt')
        except OSError:
            self.skipTest('symlink privilege unavailable')  # Windows without admin/Developer Mode
        self.scan()
        self.assertEqual(list_roots(self.db)[0]['files'],0)
        with self.assertRaises(ValueError):scan_folder(self.root/'외부연결',self.db)

    def test_stale_contents_are_not_sent_to_ai_or_handover(self):
        path=self.write('회의자료.txt','운영위원회 이전내용')
        self.scan();self.index()
        ident=self.search('운영위원회')[0]['id']
        path.write_text('새로운 내용으로 변경하였습니다.',encoding='utf-8')
        with self.assertRaises(ValueError):indexed_evidences([ident],self.db)
        with self.assertRaises(ValueError):files_for_handover([ident],self.db)

    def test_metadata_only_and_overlapping_roots(self):
        (self.root/'교육사진.png').write_bytes(b'fake image, never opened by indexer')
        with (self.root/'대용량보고서.txt').open('wb') as f:f.truncate(MAX_FILE_BYTES+1)
        child=self.root/'부서자료';child.mkdir()
        self.scan()
        self.assertEqual(self.index()['indexed'],0)
        self.assertEqual(self.search('교육사진')[0]['status'],'name_only')
        self.assertEqual(self.search('대용량보고서')[0]['status'],'name_only')
        with self.assertRaises(ValueError):scan_folder(child,self.db)

    def test_query_literals_filters_and_index_removal_leave_originals(self):
        path=self.write('사업보고서.txt','운영위원회 교육계획 및 예산자료')
        self.scan();self.index()
        self.assertEqual(len(self.search('운영위원회 교육계획',suffix='.txt')),1)
        self.assertEqual(self.search('운영위원회',suffix='.pdf'),[])
        self.assertEqual(self.search('공공"OR"공공'),[])
        with self.assertRaises(ValueError):self.search('교')
        forget_root(self.root,self.db)
        self.assertEqual(list_roots(self.db),[])
        self.assertEqual(self.search('운영위원회'),[])
        self.assertTrue(path.exists())

    def test_pdf_index_never_runs_slow_ocr(self):
        import pymupdf
        path=self.root/'스캔예시.pdf'
        with pymupdf.open() as doc:
            doc.new_page();doc.save(path)
        self.scan()
        with patch('pymupdf.Page.get_textpage_ocr',side_effect=AssertionError('OCR should not run')) as ocr:
            self.assertEqual(self.index()['no_text'],1)
            ocr.assert_not_called()
        self.assertEqual(self.search('스캔예시')[0]['status'],'no_text')
