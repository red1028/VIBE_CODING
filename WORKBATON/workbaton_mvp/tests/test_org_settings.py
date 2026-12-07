"""기관 설정: per-agency defaults, own HWPX form, extra work areas."""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
import org_settings
from engine import Evidence


def hwpx_bytes():
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as archive:
        archive.writestr('mimetype', 'application/hwp+zip')
        archive.writestr('Contents/section0.xml', '<x/>')
    return out.getvalue()


class OrgSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'BRIDGE_DB_PATH': str(Path(self.tmp.name) / 'bridge.sqlite3'), 'BRIDGE_AI_PRELOAD': '0', 'BRIDGE_AUTO_CHECK': '0'})
        env.start(); self.addCleanup(env.stop)

    def test_defaults_save_and_validation(self):
        self.assertEqual(org_settings.load()['mask_default'], True)
        saved = org_settings.save({'org': '○○부', 'dept': '운영지원과', 'extra_areas': '민원, 감사,감사, x, 정보화'})
        self.assertEqual(saved['extra_areas'], '민원, 감사, 정보화')     # dedup, too-short word dropped
        self.assertEqual(org_settings.org_label(), '○○부 운영지원과')
        with self.assertRaises(ValueError):
            org_settings.save({'org': '가' * 101})

    def test_extra_areas_group_work_cards(self):
        from work_guide import build_guide
        evidence = [Evidence('a', '민원.txt', '1행', '민원 처리 기한은 2026-11-20까지입니다.', '일정')]
        self.assertNotIn('민원', [c['title'] for c in build_guide(evidence, today=date(2026, 11, 7))['cards']])
        org_settings.save({'extra_areas': '민원'})
        self.assertEqual([c['title'] for c in build_guide(evidence, today=date(2026, 11, 7))['cards']], ['민원'])

    def test_template_accepts_only_hwpx_and_switches_export_style(self):
        from handover_export import hwpx_options
        with self.assertRaises(ValueError):
            org_settings.save_template(b'not a zip')
        org_settings.save({'footer': '○○부 업무 인계'})
        self.assertEqual(hwpx_options()['page']['footer'], '○○부 업무 인계')
        org_settings.save_template(hwpx_bytes())
        self.assertEqual(hwpx_options(), {'templatePath': str(org_settings.template_path())})
        org_settings.clear_template()
        self.assertIn('gongmun', hwpx_options())

    def test_real_template_export(self):
        from handover_export import hwpx_status, official_markdown, to_hwpx, HWPX_OPTIONS
        if not hwpx_status()[0]:
            self.skipTest('kordoc bundle not prepared')
        evidence = [Evidence('E-a', 'a.txt', '1행', '보고 마감은 2026-11-20까지', '일정')]
        text = official_markdown('- 보고 마감 [근거: E-a]', evidence, today=date(2026, 11, 7))
        form, _ = to_hwpx(text, HWPX_OPTIONS)                 # any real HWPX can be a form
        org_settings.save_template(form)
        data, _ = to_hwpx(text, {'templatePath': str(org_settings.template_path())})
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            body = ''.join(archive.read(n).decode('utf-8', 'ignore') for n in archive.namelist() if n.startswith('Contents/section'))
        self.assertIn('업무 인수인계서', body)

    def test_dialog_opens(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(ROOT / 'app/main.py'), default_timeout=60).run()
        app.button(key='open_org_settings').click().run()
        self.assertEqual(len(app.exception), 0, [e.message for e in app.exception])
        self.assertTrue(any(t.label == '기관명' for t in app.text_input))


if __name__ == '__main__':
    unittest.main()
