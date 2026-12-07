"""People see '근거 3 · 파일 · 위치'; the stored evidence IDs stay exactly as they were."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import draft, extract, Evidence  # noqa: E402
from demo import sample_documents  # noqa: E402
from handover_brief import build_brief, brief_markdown  # noqa: E402
import source_refs as refs  # noqa: E402

CODE = r'E-[0-9a-f]{12}'


class SourceRefTests(unittest.TestCase):
    def setUp(self):
        self.evidences, _ = extract(sample_documents(date(2026, 11, 8)))
        self.report = draft(self.evidences)

    def test_editor_round_trip_is_exact(self):
        """An untouched draft must never look edited (else '저장하지 않은 수정' appears for nothing)."""
        shown = refs.to_display(self.report, self.evidences)
        self.assertNotRegex(shown, CODE)
        self.assertRegex(shown, r'\*\*\[근거 \d+\]\*\*')
        self.assertEqual(refs.to_storage(shown, self.evidences), self.report)

    def test_edits_keep_their_sources(self):
        shown = refs.to_display(self.report, self.evidences)
        first = next(line for line in shown.splitlines() if '[근거 ' in line)
        edited = shown.replace(first, '- 날짜를 고친 문장 ' + first[first.index('**[근거'):])
        stored = refs.to_storage(edited, self.evidences)
        self.assertIn('- 날짜를 고친 문장 **[근거: E-', stored)

    def test_typed_number_can_cite_and_unknown_number_stays(self):
        stored = refs.to_storage('- 새 줄 [근거 2]\n- 없는 번호 [근거 999]', self.evidences)
        self.assertIn(f'[근거: {self.evidences[1].id}]', stored)
        self.assertIn('[근거 999]', stored)

    def test_ai_answer_ids_become_numbers(self):
        e = self.evidences[4]
        shown = refs.readable_ids(f'11월 13일까지입니다. [{e.id}] (근거 {e.id} · 파일)', self.evidences)
        self.assertNotRegex(shown, CODE)
        self.assertIn('[근거 5]', shown)

    def test_labels_and_used_numbers(self):
        e = self.evidences[2]
        self.assertEqual(refs.label(e, refs.numbering(self.evidences)), f'근거 3 · {refs.where(e)}')
        self.assertNotIn('E-', refs.where(e))
        self.assertEqual([n for n, _ in refs.used_numbers('[근거 3] [근거 1] [근거 3]', self.evidences)], [3, 1])

    def test_downloaded_markdown_has_file_and_place_not_codes(self):
        brief = build_brief(self.evidences, today=date(2026, 11, 8))
        text = refs.file_sources(brief_markdown(brief), self.evidences)
        self.assertNotRegex(text, CODE)
        self.assertIn('(출처: 체험용_', text)

    def test_neighbors_are_the_sentences_around_it_in_the_same_file(self):
        same = [e for e in self.evidences if e.filename == self.evidences[1].filename]
        before, after, total = refs.neighbors(same[1], self.evidences)
        self.assertEqual([e.id for e in before], [same[0].id])
        self.assertEqual([e.id for e in after], [same[2].id] if len(same) > 2 else [])
        self.assertEqual(total, len(same))
        self.assertTrue(all(e.filename == same[1].filename for e in before + after))
        first_before, _, _ = refs.neighbors(same[0], self.evidences)
        self.assertEqual(first_before, [])                                  # nothing before the first line

    def test_unknown_id_is_left_alone(self):
        other = [Evidence('E-aaaaaaaaaaaa', 'a.txt', '1행', '내용', '기타')]
        self.assertEqual(refs.to_display('[근거: E-bbbbbbbbbbbb]', other), '[근거: E-bbbbbbbbbbbb]')


if __name__ == '__main__':
    unittest.main()
