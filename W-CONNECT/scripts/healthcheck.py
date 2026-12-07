"""컨테이너 헬스체크(인라인 python -c 대신 파일로 실행)."""
import sys
import urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=4) as r:
        sys.exit(0 if r.status == 200 else 1)
except Exception:
    sys.exit(1)
