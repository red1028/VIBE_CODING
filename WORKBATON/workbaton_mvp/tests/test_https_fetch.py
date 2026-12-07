"""HTTPS download helper: OS trust store (corporate TLS inspection) without turning verification off.
Offline only: no external network is used."""
import ssl
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

import https_fetch  # noqa: E402


class SystemTrustTest(unittest.TestCase):
    def test_context_uses_os_store_and_still_verifies(self):
        context = https_fetch.system_trust_context()
        self.assertIsNotNone(context, 'truststore must be installed (requirements.txt)')
        self.assertEqual(type(context).__module__.split('.')[0], 'truststore')
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_https_requests_go_through_system_trust_adapter(self):
        session = https_fetch._session()
        try:
            adapter = session.get_adapter('https://huggingface.co/x')
            self.assertEqual(type(adapter).__name__, '_SystemTrustAdapter')
            self.assertIsNot(session.verify, False)
        finally:
            session.close()

    def test_falls_back_to_default_verification_without_truststore(self):
        with patch.dict(sys.modules, {'truststore': None}):
            self.assertIsNone(https_fetch.system_trust_context())
            session = https_fetch._session()
        try:
            self.assertNotEqual(type(session.get_adapter('https://example.org/')).__name__, '_SystemTrustAdapter')
            self.assertIs(session.verify, True)
        finally:
            session.close()

    def test_non_https_addresses_are_still_refused(self):
        for url in ('http://example.org/model.gguf', 'file:///C:/model.gguf', 'ftp://example.org/x'):
            with self.assertRaises(ValueError):
                https_fetch.open_url(url)

    def test_source_never_disables_verification(self):
        source = (ROOT / 'app' / 'https_fetch.py').read_text(encoding='utf-8')
        self.assertNotIn('verify=False', source)
        self.assertNotIn('CERT_NONE', source)


if __name__ == '__main__':
    unittest.main()
