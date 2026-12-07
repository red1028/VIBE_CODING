"""Company API tests use mocked transport and never bind ports or call a service."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from ai_provider import (
    AIError, CompanyAI, MAX_RESPONSE_BYTES, _NoRedirect,
    check_connection, company_answer, complete,
)
from engine import Evidence


class CompanyAITests(unittest.TestCase):
    def setUp(self):
        self.config = CompanyAI('https://ai.example.invalid/v1', 'company-model', 'secret-test-key')

    def mock_response(self, opener, payload):
        response = MagicMock()
        response.read.return_value = json.dumps(payload).encode('utf-8')
        opener.return_value.open.return_value.__enter__.return_value = response

    def response(self, text='확인된 업무입니다. [E-demo]', reason='stop'):
        return {'choices': [{'message': {'content': text}, 'finish_reason': reason}]}

    def test_endpoint_and_validation(self):
        for base in ('https://ai.example.invalid', 'https://ai.example.invalid/v1/',
                     'https://ai.example.invalid/v1/chat/completions'):
            self.assertEqual(CompanyAI(base, 'm').endpoint(),
                             'https://ai.example.invalid/v1/chat/completions')
        self.assertEqual(CompanyAI('http://127.0.0.1:8080/api', 'm').endpoint(),
                         'http://127.0.0.1:8080/api/chat/completions')
        for base in ('file:///tmp/key', 'https://user:password@ai.invalid/v1',
                     'https://ai.invalid/v1?api_key=key', 'https://ai.invalid/#fragment',
                     'https://ai.invalid:bad', 'https://ai.invalid/\nheader'):
            with self.subTest(base=base), self.assertRaises(AIError):
                CompanyAI(base, 'm').endpoint()
        with self.assertRaises(AIError):
            CompanyAI('https://ai.invalid', '').endpoint()
        with self.assertRaises(AIError):
            CompanyAI('https://ai.invalid', 'm', 'key\nheader').endpoint()
        self.assertNotIn('secret-test-key', repr(self.config))

    @patch('ai_provider.build_opener')
    def test_answer_sends_only_retrieved_evidence(self, opener):
        self.mock_response(opener, self.response())
        evidence = [Evidence('E-demo', 'plan.txt', '6행', '11월 업무 계획을 작성한다.', '일정'),
                    Evidence('E-other', 'unrelated.txt', '1행', 'ZZZZ YYYY', '기타')]
        text, hits = company_answer('11월', evidence, self.config)
        request = opener.return_value.open.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload['model'], 'company-model')
        self.assertEqual(request.get_header('Authorization'), 'Bearer secret-test-key')
        self.assertEqual(opener.return_value.open.call_args.kwargs['timeout'], 30)
        context = json.loads(payload['messages'][1]['content'])
        self.assertEqual([e['id'] for e in context['evidence']], ['E-demo'])
        self.assertNotIn('secret-test-key', request.data.decode())
        self.assertEqual(hits, evidence[:1])
        self.assertIn('E-demo', text)

    @patch('ai_provider.build_opener')
    def test_no_evidence_means_no_api_call(self, opener):
        text, hits = company_answer('11월', [], self.config)
        self.assertEqual(hits, [])
        self.assertIn('찾지 못했습니다', text)
        opener.assert_not_called()

    @patch('ai_provider.build_opener')
    def test_connection_test_contains_no_documents(self, opener):
        self.mock_response(opener, self.response('OK'))
        check_connection(self.config)
        request = opener.return_value.open.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload['messages'], [{'role': 'user', 'content': 'Reply only: OK'}])

    @patch('ai_provider.build_opener')
    def test_errors_never_expose_server_body_or_key(self, opener):
        for code in (302, 401, 403, 404, 429, 500):
            opener.return_value.open.side_effect = HTTPError(
                'https://ai.invalid', code, 'secret-test-key', {}, io.BytesIO(b'secret-test-key'))
            with self.subTest(code=code), self.assertRaises(AIError) as error:
                complete(self.config, [])
            self.assertNotIn('secret-test-key', str(error.exception))
        opener.return_value.open.side_effect = URLError('secret-test-key')
        with self.assertRaises(AIError) as error:
            complete(self.config, [])
        self.assertNotIn('secret-test-key', str(error.exception))

    @patch('ai_provider.build_opener')
    def test_malformed_empty_truncated_and_large_responses(self, opener):
        for payload in ({}, {'choices': []}, self.response(''), self.response(reason='length')):
            self.mock_response(opener, payload)
            with self.subTest(payload=payload), self.assertRaises(AIError):
                complete(self.config, [])
        response = opener.return_value.open.return_value.__enter__.return_value
        for body in (b'not json', b'x' * (MAX_RESPONSE_BYTES + 1)):
            response.read.return_value = body
            with self.assertRaises(AIError):
                complete(self.config, [])

    def test_redirect_cannot_forward_authorization(self):
        self.assertIsNone(_NoRedirect().redirect_request(None, None, 302, '', {}, 'https://other.invalid'))

    @patch('ai_provider.build_opener')
    def test_invalid_question_does_not_call_api(self, opener):
        for question in (' ', 'x' * 4001):
            with self.assertRaises(AIError):
                company_answer(question, [], self.config)
        opener.assert_not_called()


if __name__ == '__main__':
    unittest.main()
