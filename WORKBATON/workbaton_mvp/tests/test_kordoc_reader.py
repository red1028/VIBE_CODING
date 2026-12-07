"""No network or runtime required for adapter contract and provenance tests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from kordoc_reader import result_blocks,configuration,read_kordoc,enabled_for
from engine import content_fingerprint


class KordocReaderTests(unittest.TestCase):
    def test_table_rows_preserve_labels_and_merged_cell_information(self):
        result={'success':True,'metadata':{'pageMode':'section'},'blocks':[{'type':'table','pageNumber':2,'table':{'cells':[
            [{'text':'업무'},{'text':'담당'}],
            [{'text':'교육','rowSpan':2,'colSpan':1},{'text':'가상교육팀'}]]}}]}
        blocks=result_blocks(result)
        self.assertEqual(len(blocks),2)
        self.assertIn('섹션 2 (쪽 근사)',blocks[1][0])
        self.assertIn('첫행: 담당',blocks[1][1]);self.assertIn('가상교육팀',blocks[1][1])
        self.assertIn('병합 2행×1열',blocks[1][1])

    def test_nested_table_is_not_duplicated_as_flattened_text(self):
        child={'type':'table','table':{'cells':[[{'text':'안쪽 값'}]]}}
        result={'success':True,'blocks':[{'type':'table','table':{'cells':[[{'text':'앞글 안쪽 값','blocks':[{'type':'paragraph','text':'앞글'},child]}]]}}]}
        blocks=result_blocks(result)
        self.assertEqual(sum('안쪽 값' in text for _,text in blocks),1)
        self.assertIn('앞글',blocks[0][1])

    def test_true_page_numbers_are_distinguished_from_unknown_pages(self):
        blocks=result_blocks({'success':True,'metadata':{'pageMode':'layout'},'blocks':[{'type':'paragraph','pageNumber':3,'text':'교육 계획'}]})
        self.assertIn('3쪽',blocks[0][0])
        with self.assertRaises(ValueError):result_blocks({'success':False})
        with self.assertRaises(ValueError):result_blocks({'success':True,'blocks':[]})

    def test_missing_or_mismatched_runtime_is_explicit(self):
        with patch.dict(os.environ,{'BRIDGE_HANGUL_READER':'builtin'},clear=True):self.assertIsNone(configuration())
        with patch.dict(os.environ,{'BRIDGE_KORDOC_NODE':'missing','BRIDGE_HANGUL_READER':'kordoc'},clear=True):
            with self.assertRaises(ValueError):configuration()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'node').touch();(root/'dist').mkdir();(root/'dist/index.js').touch()
            (root/'package.json').write_text('{"version":"0.0.0"}')
            with patch.dict(os.environ,{'BRIDGE_KORDOC_NODE':str(root/'node'),'BRIDGE_KORDOC_PACKAGE':str(root),'BRIDGE_HANGUL_READER':'kordoc'},clear=True):
                with self.assertRaisesRegex(ValueError,'설치 버전'):configuration()

    def test_utf8_package_json_loads_on_korean_windows_locale(self):
        """Korean Windows defaults to cp949; kordoc's package.json contains '—' and silently disabled HWPX."""
        import kordoc_reader
        from kordoc_reader import VERSION
        real_read_text=Path.read_text
        def cp949_default(self,encoding=None,errors=None,newline=None):
            return real_read_text(self,encoding=encoding or 'cp949',errors=errors)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'node').touch();(root/'dist').mkdir();(root/'dist/index.js').touch()
            (root/'package.json').write_text('{"version":"%s","description":"HWP — 파서"}'%VERSION,encoding='utf-8')
            with patch.dict(os.environ,{'BRIDGE_KORDOC_NODE':str(root/'node'),'BRIDGE_KORDOC_PACKAGE':str(root),'BRIDGE_HANGUL_READER':'kordoc'},clear=True),\
                 patch.object(Path,'read_text',cp949_default):
                node,package=kordoc_reader._configuration()
            self.assertEqual(package,root)

    def test_auto_keeps_tested_hwp_reader_until_real_file_compatibility_is_verified(self):
        with patch.dict(os.environ, {'BRIDGE_HANGUL_READER':'auto'}), patch('kordoc_reader.configuration',return_value=('node','package')):
            self.assertFalse(enabled_for('.hwp'))
            self.assertTrue(enabled_for('.hwpx'))
        with patch.dict(os.environ, {'BRIDGE_HANGUL_READER':'kordoc'}), patch('kordoc_reader.configuration',return_value=('node','package')):
            self.assertTrue(enabled_for('.hwp'))

    def test_parser_switch_changes_hwp_and_hwpx_index_fingerprint(self):
        with patch('kordoc_reader.configuration',return_value=None):
            first=content_fingerprint('sample.hwpx',b'content')
        with patch('kordoc_reader.configuration',return_value=('node','package')):
            second=content_fingerprint('sample.hwpx',b'content')
        self.assertNotEqual(first,second)
