"""Regression coverage for native picker, automatic indexing, TXT/MD/PPTX body search."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from engine import extract
from file_index import scan_folder,index_contents,search_files,list_roots,connect_index
from folder_picker import pick_folder,FolderPickerError
from index_jobs import IndexJobs


def presentation():
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w') as z:
        z.writestr('ppt/presentation.xml','''<p:presentation xmlns:p="urn:p" xmlns:r="urn:r"><p:sldIdLst><p:sldId r:id="r2"/><p:sldId r:id="r1"/></p:sldIdLst></p:presentation>''')
        z.writestr('ppt/_rels/presentation.xml.rels','''<Relationships><Relationship Id="r1" Target="slides/slide1.xml"/><Relationship Id="r2" Target="slides/slide2.xml"/></Relationships>''')
        for i,text in [(1,'하반기 예산검토'),(2,'상반기 인수인계 준비')]:
            z.writestr(f'ppt/slides/slide{i}.xml',f'<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>')
    return output.getvalue()


class SearchRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve();self.root=self.base/'업무';self.root.mkdir();self.db=self.base/'index.sqlite3'

    def test_txt_md_body_words_punctuation_any_all_and_phrase(self):
        (self.root/'파일A.txt').write_text('일반문서 본문전용기억단어\n교육 준비 사항',encoding='utf-8')
        (self.root/'파일B.md').write_text('# 제목\n마크다운 본문전용기억단어\n출장\u200b정산 필요',encoding='utf-8')
        scan_folder(self.root,self.db);index_contents(self.root,self.db)
        self.assertEqual(len(search_files('본문전용기억단어',self.db)),2)
        self.assertEqual(search_files('본문전용기억단어',self.db,names_only=True),[])
        self.assertEqual(len(search_files('본문전용기억단어, 없는단어',self.db,match_mode='any')),2)
        self.assertEqual(search_files('본문전용기억단어 없는단어',self.db,match_mode='all'),[])
        self.assertEqual(len(search_files('교육 준비',self.db,match_mode='phrase')),1)
        self.assertEqual(len(search_files('출장정산',self.db)),1)

    def test_background_index_continues_after_first_batch_and_reuses_active_job(self):
        for i in range(32):(self.root/f'문서{i:02}.md').write_text(f'자동본문 준비 자료 {i}',encoding='utf-8')
        jobs=IndexJobs();ident=jobs.start(self.root,self.db)
        active=[j for j in jobs.snapshots(self.db) if j['state'] in ('queued','scanning','indexing')]
        if active:self.assertEqual(jobs.start(self.root,self.db),ident)
        self.assertEqual(jobs.wait(ident,10),'done')
        stats=list_roots(self.db)[0]
        self.assertEqual(stats['indexed'],32);self.assertEqual(stats['pending'],0)
        self.assertEqual(len(search_files('자동본문',self.db)),32)

    def test_pptx_body_search_and_actual_slide_order(self):
        data=presentation();path=self.root/'최종자료.pptx';path.write_bytes(data)
        evidence,logs=extract([(str(path),data)])
        self.assertFalse(any(line.startswith('오류:') for line in logs))
        self.assertIn('상반기',evidence[0].text);self.assertIn('슬라이드 1',evidence[0].location)
        scan_folder(self.root,self.db);index_contents(self.root,self.db)
        self.assertEqual(len(search_files('인수인계',self.db)),1)
        self.assertEqual(path.read_bytes(),data)

    def test_utf16_txt_and_json_code_search(self):
        (self.root/'예전메모.txt').write_bytes('유니코드 업무정리'.encode('utf-16'))
        (self.root/'설정예시.json').write_text('{"메모":"시연전용검색어"}',encoding='utf-8')
        scan_folder(self.root,self.db);index_contents(self.root,self.db)
        self.assertEqual(len(search_files('업무정리',self.db)),1)
        self.assertEqual(len(search_files('시연전용검색어',self.db)),1)

    def test_migration_normalizes_cached_body_without_opening_originals(self):
        (self.root/'초안.md').write_text('일정 검토',encoding='utf-8')
        scan_folder(self.root,self.db);index_contents(self.root,self.db)
        c=connect_index(self.db)
        with c:
            c.execute("UPDATE pc_files SET body='일정\n검토'")
            c.execute("UPDATE pc_index_meta SET value='1' WHERE key='search_version'")
        c.close()
        with patch('pathlib.Path.read_bytes',side_effect=AssertionError('must not read originals')):
            self.assertEqual(len(search_files('일정 검토',self.db,match_mode='phrase')),1)

    def test_picker_unicode_cancel_error_timeout_and_frozen_entrypoint(self):
        with patch('folder_picker.subprocess.run',return_value=subprocess.CompletedProcess([],0,json.dumps({'path':str(self.root)}),'')) as run:
            self.assertEqual(pick_folder(self.root),str(self.root))
            self.assertFalse(run.call_args.kwargs.get('shell',False))
        with patch('folder_picker.subprocess.run',return_value=subprocess.CompletedProcess([],0,'{"path":""}','')):
            self.assertEqual(pick_folder(self.root),'')
        with patch('folder_picker.subprocess.run',side_effect=subprocess.TimeoutExpired('picker',300)):
            with self.assertRaises(FolderPickerError):pick_folder(self.root)
        with patch('folder_picker.subprocess.run',return_value=subprocess.CompletedProcess([],1,'{}','private internal error')):
            with self.assertRaises(FolderPickerError):pick_folder(self.root)
        with patch.object(sys,'frozen',True,create=True),patch('folder_picker.subprocess.run',return_value=subprocess.CompletedProcess([],0,'{"path":""}','')) as run:
            pick_folder(self.root)
            self.assertEqual(run.call_args.args[0][1],'--pick-folder')

    def test_background_job_can_be_cancelled_without_deleting_pending_sources(self):
        from threading import Event
        (self.root/'중지예시.md').write_text('중지 후 다시 읽을 자료',encoding='utf-8')
        jobs=IndexJobs();entered=Event();release=Event()
        def pause_index(*args,**kwargs):
            entered.set();release.wait(5)
            kwargs['on_progress'](0,1)
            return {'indexed':0,'no_text':0,'errors':[]}
        with patch('index_jobs.index_contents',side_effect=pause_index):
            ident=jobs.start(self.root,self.db)
            self.assertTrue(entered.wait(5))
            jobs.cancel(ident);release.set()
            self.assertEqual(jobs.wait(ident,5),'cancelled')
        self.assertEqual(list_roots(self.db)[0]['pending'],1)
        self.assertTrue((self.root/'중지예시.md').exists())

    def test_content_index_yields_to_ai_and_remains_cancellable(self):
        import time
        from resident_ai import INFERENCE_ACTIVE
        for i in range(2):(self.root/f'대기{i}.md').write_text('AI 처리 중 색인 양보',encoding='utf-8')
        jobs=IndexJobs();INFERENCE_ACTIVE.set()
        try:
            ident=jobs.start(self.root,self.db)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                roots=list_roots(self.db)
                if roots and roots[0]['indexed']==1:break
                time.sleep(.02)
            self.assertEqual(list_roots(self.db)[0]['indexed'],1)
            jobs.cancel(ident)
            self.assertEqual(jobs.wait(ident,5),'cancelled')
            self.assertEqual(list_roots(self.db)[0]['pending'],1)
        finally:INFERENCE_ACTIVE.clear()
