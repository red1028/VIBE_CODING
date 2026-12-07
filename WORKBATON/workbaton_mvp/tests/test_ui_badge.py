"""Header badge must not claim the built-in AI is ready when no model is installed."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

import ui  # noqa: E402


def rendered_badge(ai_mode, local_ready):
    html = []
    with patch.object(ui.st, 'markdown', side_effect=lambda body, **kw: html.append(body)):
        ui.workspace_header([], False, 0, [], [], ai_mode, show_overview=False, current_page='처음 오셨나요?', local_ready=local_ready)
    return next(h for h in html if 'wb-mode-badge' in h)


class HeaderBadgeTest(unittest.TestCase):
    def test_ready_model_shows_ready(self):
        badge = rendered_badge('내장 로컬 AI', True)
        self.assertIn('AI 준비 · ', badge)                  # 'AI 준비 · <model in use> · 인터넷 없이 작동'
        self.assertIn('인터넷 없이 작동', badge)
        self.assertNotIn('wb-mode-badge-pending', badge)

    def test_missing_model_never_claims_ready(self):
        badge = rendered_badge('내장 로컬 AI', False)
        self.assertNotIn('AI 준비 · 인터넷 없이 작동', badge)
        self.assertIn('AI 모델 준비 필요', badge)
        self.assertIn('wb-mode-badge-pending', badge)

    def test_other_modes_unchanged(self):
        self.assertIn('문서 검색만 사용', rendered_badge('로컬 근거 검색', False))
        self.assertIn('기관 AI 사용', rendered_badge('회사 AI API', False))


if __name__ == '__main__':
    unittest.main()
