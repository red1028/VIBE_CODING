"""W-CONNECT 실행 설정.

모든 내부 주소·비밀정보는 환경변수로만 주입한다. 운영(production) 모드에서는
안전하지 않은 설정(SQLite, 데모 계정, 비보안 쿠키, HTTP 공개 주소)을 기동 단계에서 차단한다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass
class Settings:
    mode: str = "demo"
    data_dir: Path = ROOT / "data"
    database_url: str = ""
    demo_password: str = ""
    session_hours: int = 8
    session_idle_minutes: int = 60
    cookie_secure: bool = False
    public_origin: str = ""
    allow_org_share: bool = True
    max_upload_mb: int = 12
    max_pdf_pages: int = 10
    login_max_failures: int = 5
    login_lock_minutes: int = 15
    rate_limit_per_minute: int = 600
    login_rate_per_minute: int = 20
    ocr_engine: str = "auto"
    ocr_model_dir: Path = ROOT / "models" / "ocr"
    ocr_internal_url: str = ""
    tesseract_cmd: str = ""
    llm_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_timeout: int = 60
    auth_mode: str = "local"
    trusted_header: str = "X-Remote-User"
    trusted_proxies: list[str] = field(default_factory=list)
    metrics_token: str = ""
    org_name: str = "한국서부발전"
    brand_name: str = "W-CONNECT"
    brand_color: str = "#1d4ed8"

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"

    @property
    def image_dir(self) -> Path:
        return self.data_dir / "images"


def load_settings() -> Settings:
    mode = (os.getenv("APP_MODE") or "demo").strip().lower()
    if mode in ("development", "dev"):
        mode = "demo"
    if mode not in ("demo", "production"):
        raise RuntimeError("APP_MODE는 demo 또는 production 이어야 합니다")
    data_dir = Path(os.getenv("DATA_DIR") or (ROOT / "data")).resolve()
    s = Settings(
        mode=mode,
        data_dir=data_dir,
        database_url=os.getenv("DATABASE_URL") or f"sqlite:///{(data_dir / 'wconnect.db').as_posix()}",
        demo_password=os.getenv("DEMO_PASSWORD", "Wconnect-demo-2026!" if mode == "demo" else ""),
        session_hours=_int("SESSION_HOURS", 8),
        session_idle_minutes=_int("SESSION_IDLE_MINUTES", 60),
        cookie_secure=_bool("COOKIE_SECURE", mode == "production"),
        public_origin=(os.getenv("PUBLIC_ORIGIN") or "").rstrip("/"),
        allow_org_share=_bool("ALLOW_ORGANIZATION_SHARE", mode == "demo"),
        max_upload_mb=_int("MAX_UPLOAD_MB", 12),
        max_pdf_pages=_int("MAX_PDF_PAGES", 10),
        login_max_failures=_int("LOGIN_MAX_FAILURES", 5),
        login_lock_minutes=_int("LOGIN_LOCK_MINUTES", 15),
        rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", 600),
        login_rate_per_minute=_int("LOGIN_RATE_PER_MINUTE", 20),
        ocr_engine=(os.getenv("OCR_ENGINE") or "auto").lower(),
        ocr_model_dir=Path(os.getenv("OCR_MODEL_DIR") or (ROOT / "models" / "ocr")).resolve(),
        ocr_internal_url=os.getenv("OCR_INTERNAL_URL", ""),
        tesseract_cmd=os.getenv("TESSERACT_CMD", ""),
        llm_url=os.getenv("LLM_INTERNAL_URL", ""),
        llm_model=os.getenv("LLM_MODEL", ""),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_timeout=_int("LLM_TIMEOUT", 60),
        auth_mode=(os.getenv("AUTH_MODE") or "local").lower(),
        trusted_header=os.getenv("TRUSTED_HEADER_NAME", "X-Remote-User"),
        trusted_proxies=[x.strip() for x in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if x.strip()],
        metrics_token=os.getenv("METRICS_TOKEN", ""),
        org_name=os.getenv("ORG_NAME", "한국서부발전"),
        brand_name=os.getenv("BRAND_NAME", "W-CONNECT"),
        brand_color=os.getenv("BRAND_COLOR", "#1d4ed8"),
    )
    validate_settings(s)
    return s


def validate_settings(s: Settings) -> None:
    """운영 모드 안전장치. 위반 시 기동을 중단한다."""
    if s.mode != "production":
        return
    problems = []
    if s.database_url.startswith("sqlite"):
        problems.append("운영 모드에서는 SQLite를 사용할 수 없습니다(PostgreSQL DATABASE_URL 필요)")
    if s.demo_password:
        problems.append("운영 모드에서는 DEMO_PASSWORD를 설정할 수 없습니다")
    if not s.cookie_secure:
        problems.append("운영 모드에서는 COOKIE_SECURE=true 여야 합니다")
    if not s.public_origin.startswith("https://"):
        problems.append("운영 모드에서는 PUBLIC_ORIGIN이 https:// 주소여야 합니다")
    if s.auth_mode == "header" and not s.trusted_proxies:
        problems.append("AUTH_MODE=header 사용 시 TRUSTED_PROXY_IPS가 필요합니다")
    if s.auth_mode not in ("local", "header"):
        problems.append("AUTH_MODE는 local 또는 header 입니다")
    if problems:
        raise RuntimeError("; ".join(problems))


settings = load_settings()
