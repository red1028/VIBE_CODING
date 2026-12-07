"""HTTPS-only download helper for pinned model and engine files.

Built on `requests` (bundled with Streamlit): only http/https schemes exist (no file://), certificates
are verified, and every redirect hop must stay HTTPS. http:// is accepted only for 127.0.0.1 (tests).

Certificates are verified against the operating system's trust store (via `truststore`), the same way
the browser does. Public-sector networks commonly inspect HTTPS with an organisation root certificate
that the IT department installs in Windows; Python's own bundle does not know it, and Python 3.13+
strict checks also reject such certificates. Verification is never switched off; if `truststore` is
unavailable the default `requests` verification is used.
"""
from __future__ import annotations
from urllib.parse import urlsplit


def _allowed(url):
    parts = urlsplit(url)
    return parts.scheme == 'https' or (parts.scheme == 'http' and parts.hostname == '127.0.0.1')


def system_trust_context():
    """An SSLContext that verifies with the OS trust store, or None if truststore is unavailable."""
    try:
        import ssl
        import truststore
    except ImportError:
        return None
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _session():
    import requests
    from requests.adapters import HTTPAdapter

    session = requests.Session()
    context = system_trust_context()
    if context is None:
        return session

    class _SystemTrustAdapter(HTTPAdapter):
        def init_poolmanager(self, *args, **kwargs):
            kwargs['ssl_context'] = context
            return super().init_poolmanager(*args, **kwargs)

        def proxy_manager_for(self, proxy, **kwargs):
            kwargs['ssl_context'] = context
            return super().proxy_manager_for(proxy, **kwargs)

    session.mount('https://', _SystemTrustAdapter())
    return session


class Download:
    """Minimal response: .status, .read(n), .close() (what the download loops use)."""

    def __init__(self, response, session=None):
        self._response = response
        self._session = session
        self.status = response.status_code

    def read(self, size):
        return self._response.raw.read(size, decode_content=True)

    def close(self):
        self._response.close()
        if self._session is not None:
            self._session.close()


def open_url(url, headers=None, timeout=60):
    """GET url and return an open Download. Raises ValueError for non-HTTPS addresses and OSError
    for HTTP errors; connection problems raise requests' ConnectionError (an OSError subclass)."""
    if not _allowed(url):
        raise ValueError('HTTPS 주소만 사용할 수 있습니다.')
    session = _session()
    try:
        response = session.get(url, headers=dict(headers or {}), timeout=timeout, stream=True, allow_redirects=True)
    except BaseException:
        session.close()
        raise
    if not all(_allowed(hop.url) for hop in [*response.history, response]):
        response.close(); session.close()
        raise ValueError('다운로드 주소가 HTTPS가 아닌 곳으로 이동했습니다. 받지 않았습니다.')
    if response.status_code >= 400:
        response.close(); session.close()
        raise OSError(f'다운로드 서버 응답 오류 (HTTP {response.status_code}).')
    return Download(response, session)
