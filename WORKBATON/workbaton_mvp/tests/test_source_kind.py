"""Official documents vs personal memos vs e-mails (rule-based hint, never hides items)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from engine import Evidence, draft, extract
from source_kind import MAIL, MEMO, OFFICIAL, OTHER, classify_file
from handover_export import official_markdown


class SourceKindTests(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(classify_file('협조.eml', ['본문'])[0], MAIL)
        self.assertEqual(classify_file('내_업무메모.txt', ['수신: 총무과'])[0], MEMO)      # name wins
        self.assertEqual(classify_file('2026_교육운영계획.hwpx', ['내용'])[0], OFFICIAL)
        self.assertEqual(classify_file('문서.hwp', ['수신: 각 부서', '붙임 1. 계획서'])[0], OFFICIAL)
        self.assertEqual(classify_file('정리.md', ['작년에 헷갈렸던 부분 메모'])[0], MEMO)
        self.assertEqual(classify_file('자료.pdf', ['일반 문장'])[0], OTHER)

    def test_memo_and_mail_items_are_flagged_in_export_not_hidden(self):
        from demo import sample_documents
        evidence, _ = extract(sample_documents(date(2026, 11, 7)))
        text = official_markdown(draft(evidence), evidence, today=date(2026, 11, 7))
        self.assertIn('[메일·공식 확인 필요]', text)
        self.assertIn('(개인 메모)', text)
        self.assertIn('| 체험용_전임자메모.md | 개인 메모 |', text)
        self.assertIn('| 체험용_협조메일_강사섭외.eml | 메일 |', text)


if __name__ == '__main__':
    unittest.main()
