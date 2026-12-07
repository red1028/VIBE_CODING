"""Verify work reduction without losing evidence identity or atomic failure behavior."""
import json
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import local_ai
from ai_provider import AIError
from engine import Evidence


class ClassificationPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.e = Evidence('E-1', 'sample.txt', '1행', '공개 자료의 설명 문단입니다.', '기타')
        local_ai._CLASS_CACHE.clear()

    @patch('local_ai.generate')
    def test_dedup_preserves_original_ids_locations_and_order(self, infer):
        infer.return_value = '{"categories":["현안"]}'
        other = replace(self.e, id='E-2', location='2행')
        progress = []
        result = local_ai.classify_evidences([self.e, other], on_progress=lambda d,t: progress.append((d,t)))
        self.assertEqual([e.id for e in result], ['E-1', 'E-2'])
        self.assertEqual(result[1].location, '2행')
        self.assertEqual(self.e.category, '기타')
        self.assertEqual(len(infer.call_args.args[1]['items']), 1)
        self.assertEqual(progress[-1], (2,2))

    @patch('local_ai.generate')
    def test_short_rows_pack_more_but_long_rows_keep_budget(self, infer):
        infer.side_effect = lambda s,p,*a,**k: json.dumps({'categories':['기타']*len(p['items'])})
        rows = [replace(self.e, id=str(i), text=f'행{i} '+('내용'*200 if i>=16 else '설명')) for i in range(30)]
        local_ai.classify_evidences(rows)
        self.assertEqual(len(infer.call_args_list[0].args[1]['items']),16)
        for call in infer.call_args_list:
            self.assertLessEqual(len(json.dumps(call.args[1], ensure_ascii=False)), 2520)
            self.assertLessEqual(len(call.args[1]['items']),16)

    @patch('local_ai._classification_identity', return_value=('model',1))
    @patch('local_ai.generate', return_value='{"categories":["현안"]}')
    def test_cache_reused_only_for_identical_model_and_full_text(self, infer, identity):
        local_ai.classify_evidences([self.e], use_cache=True)
        local_ai.classify_evidences([replace(self.e,id='E-2')], use_cache=True)
        self.assertEqual(infer.call_count,1)
        identity.return_value=('model',2)
        local_ai.classify_evidences([self.e], use_cache=True)
        self.assertEqual(infer.call_count,2)
        local_ai.classify_evidences([replace(self.e,text=self.e.text+'変更')], use_cache=True)
        self.assertEqual(infer.call_count,3)

    @patch('local_ai._classification_identity', return_value=('model',1))
    @patch('local_ai.generate')
    def test_invalid_later_batch_publishes_no_partial_cache(self, infer, identity):
        rows=[replace(self.e,text=str(i)+'내용'*200) for i in range(20)]   # >16 items: always two requests
        infer.side_effect=lambda s,p,*a,**k: json.dumps({'categories':['현안']*len(p['items'])}) if infer.call_count==1 else '{}'
        with self.assertRaises(AIError):local_ai.classify_evidences(rows,use_cache=True)
        self.assertFalse(local_ai._CLASS_CACHE)
        self.assertTrue(all(e.category=='기타' for e in rows))

    @patch('local_ai.generate', return_value='{"categories":["기타","현안"]}')
    def test_hybrid_routes_mixed_and_unknown_to_ai(self, infer):
        rows=[replace(self.e,text='매월 10일 마감'), replace(self.e,text='담당자 홍길동, 마감 10일'), self.e]
        result=local_ai.classify_evidences(rows,strategy='hybrid')
        self.assertEqual(result[0].category,'일정')
        self.assertEqual(len(infer.call_args.args[1]['items']),2)
        self.assertEqual(local_ai.classification_stats()['rules'],1)

    @patch('local_ai.generate', return_value='{"categories":["일정"]}')
    def test_full_mode_still_sends_explicit_schedule_to_ai(self, infer):
        local_ai.classify_evidences([replace(self.e,text='매월 10일 마감')],strategy='full')
        infer.assert_called_once()
