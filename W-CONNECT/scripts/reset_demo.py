"""데모 데이터 초기화: DB를 지우고 가상 사용자·부서·명함으로 되돌린다(DEMO MODE 전용).
사용법: APP_MODE=demo DATA_DIR=./demo-data python scripts/reset_demo.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APP_MODE", "demo")
os.environ.setdefault("DATA_DIR", str(ROOT / "demo-data"))

from app.config import settings  # noqa: E402
from app.seed import reset_demo  # noqa: E402

if not settings.is_demo:
    raise SystemExit("DEMO MODE에서만 실행할 수 있습니다")
reset_demo()
print(f"초기화 완료: {settings.database_url}")
