"""W-CONNECT 애플리케이션 진입점."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import admin, api
from .config import ROOT, VERSION, settings
from .db import Base, SessionLocal, engine
from .security import limiter, security_headers

STATUS = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # DEMO: 자동 생성. 운영: 기동 전 alembic upgrade head (동일 스키마, 이미 있으면 무동작)
    with SessionLocal() as db:
        admin.ensure_retention(db)
    if settings.is_demo:
        from .seed import seed_if_empty
        seed_if_empty()
    yield


app = FastAPI(title="W-CONNECT", version=VERSION, lifespan=lifespan, docs_url=None if not settings.is_demo else "/api/docs",
              redoc_url=None, openapi_url="/api/openapi.json" if settings.is_demo else None)

SAFE = ("GET", "HEAD", "OPTIONS")


@app.middleware("http")
async def guard(request: Request, call_next):
    t0 = time.perf_counter()
    ip = request.client.host if request.client else "-"
    path = request.url.path
    if path.startswith("/api/") and not limiter.allow("api:" + ip, settings.rate_limit_per_minute):
        resp = JSONResponse({"detail": "요청이 너무 많습니다. 잠시 후 다시 시도하세요"}, status_code=429)
        security_headers(resp)
        return resp
    if request.method not in SAFE:
        # CSRF 방어: SameSite=Strict 쿠키 + 사용자 정의 헤더 필수 + Origin 검증
        origin = request.headers.get("origin")
        expected = settings.public_origin or str(request.base_url).rstrip("/")
        if (origin and origin.rstrip("/") != expected) or request.headers.get("x-wc-request") != "1":
            resp = JSONResponse({"detail": "허용되지 않은 요청입니다(CSRF 보호)"}, status_code=403)
            security_headers(resp)
            return resp
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > (settings.max_upload_mb + 1) * 1024 * 1024:
            resp = JSONResponse({"detail": f"요청 크기는 {settings.max_upload_mb}MB 이하여야 합니다"}, status_code=413)
            security_headers(resp)
            return resp
    response = await call_next(request)
    security_headers(response)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        key = f'{request.method} {response.status_code // 100}xx'
        STATUS[key] = STATUS.get(key, 0) + 1
        STATUS["_ms"] = STATUS.get("_ms", 0) + (time.perf_counter() - t0) * 1000
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # 입력값을 그대로 되돌려주지 않는다(개인정보·XSS 반사 방지)
    fields = sorted({".".join(str(x) for x in e.get("loc", [])[1:]) for e in exc.errors()})
    return JSONResponse({"detail": "입력값을 확인하세요: " + ", ".join(f for f in fields if f)[:200]}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def http_handler(request: Request, exc: StarletteHTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "요청을 처리할 수 없습니다"
    if exc.status_code == 404 and not request.url.path.startswith("/api/"):
        detail = "페이지를 찾을 수 없습니다"
    return JSONResponse({"detail": detail}, status_code=exc.status_code)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    return JSONResponse({"detail": "서버 내부 오류가 발생했습니다"}, status_code=500)


@app.get("/api/health")
def health():
    from sqlalchemy import text
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "version": VERSION, "mode": settings.mode}
    except Exception:
        raise HTTPException(503, "database unavailable")


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    """Prometheus 지표. 로컬호스트 또는 METRICS_TOKEN(Bearer) 보유자만 접근."""
    ip = request.client.host if request.client else ""
    tok = request.headers.get("authorization", "")
    if not (ip in ("127.0.0.1", "::1", "testclient") or (settings.metrics_token and tok == f"Bearer {settings.metrics_token}")):
        raise HTTPException(404)
    lines = ["# HELP wconnect_http_requests_total API requests by method and status class",
             "# TYPE wconnect_http_requests_total counter"]
    for k, v in sorted(STATUS.items()):
        if k.startswith("_"):
            continue
        m, s = k.split(" ")
        lines.append(f'wconnect_http_requests_total{{method="{m}",status="{s}"}} {v}')
    lines += ["# TYPE wconnect_http_request_ms_total counter", f"wconnect_http_request_ms_total {STATUS.get('_ms', 0):.1f}",
              "# TYPE wconnect_ocr_jobs_total counter",
              f'wconnect_ocr_jobs_total{{status="done"}} {api.METRICS["ocr_done"]}',
              f'wconnect_ocr_jobs_total{{status="failed"}} {api.METRICS["ocr_failed"]}',
              "# TYPE wconnect_ocr_ms_total counter", f'wconnect_ocr_ms_total {api.METRICS["ocr_ms_total"]}',
              f'wconnect_info{{version="{VERSION}",mode="{settings.mode}"}} 1']
    return PlainTextResponse("\n".join(lines) + "\n")


app.include_router(api.router)
app.include_router(admin.router)
app.mount("/", StaticFiles(directory=str(ROOT / "static"), html=True), name="web")
