# ENTERPRISE MODE 설치 — Docker/PostgreSQL 구성은 NOT TESTED

> 개발 PC에 Docker가 없어 `compose.yaml`·`Dockerfile`·NGINX 구성은 **실행 검증하지 않았습니다**.
> 검증된 부분: 운영 모드 안전장치(단위 테스트), Alembic 마이그레이션(SQLite), 백업/복원·사용자 생성 CLI(SQLite).

## 1. 구성
```
사용자 ─HTTPS─▶ NGINX(TLS, SSO 게이트웨이 헤더) ─▶ web(uvicorn, 비루트 UID 10001) ─▶ PostgreSQL 16
                                                     └▶ (선택) vLLM OpenAI 호환 서버, 내부 OCR 서버
```

## 2. 운영 모드 안전장치 (`APP_MODE=production`)
아래 중 하나라도 위반하면 **서버가 기동하지 않습니다**(`tests/test_api.py::test_production_mode_blocks_unsafe_settings`):
- `DATABASE_URL`이 SQLite → 거부 (PostgreSQL 필수)
- `DEMO_PASSWORD` 설정 → 거부 (데모 계정 없음)
- `COOKIE_SECURE=false` → 거부
- `PUBLIC_ORIGIN`이 https가 아님 → 거부
- `AUTH_MODE=header`인데 `TRUSTED_PROXY_IPS` 없음 → 거부
그 밖에 운영 기본값: 전사 공유(ORGANIZATION) 비허용, API 문서(/api/docs) 비활성화.

## 3. 절차
```sh
cp .env.example .env      # APP_MODE=production, COOKIE_SECURE=true, PUBLIC_ORIGIN=https://wconnect.내부도메인, DB_PASSWORD=...
python scripts/fetch_models.py --from <반입한 OCR 모델>     # models/ocr 에 배치(이미지에 포함됨)
mkdir -p deploy/nginx/certs  # 기관 인증서 server.crt / server.key
docker compose up -d --build
docker compose exec web python -m alembic upgrade head
docker compose exec web python scripts/create_user.py --username admin01 --name 관리자 --dept IT --admin
```
- 포트: NGINX는 기본 `127.0.0.1:8443`에만 공개. 사내 공개는 방화벽 정책에 따라 내부 IP로 변경
- 내부 LLM: `docker compose --profile llm up -d`, `.env`에 `LLM_INTERNAL_URL=http://vllm:8000/v1`, `LLM_MODEL=...`
- 백업: DB는 `pg_dump -Fc`, 이미지 볼륨은 `python scripts/backup.py backup --images-only`

## 4. SSO 연동 (리버스 프록시 헤더 방식)
1. 기관 SSO 게이트웨이(또는 NGINX auth_request)가 인증 후 사번을 `X-Remote-User` 헤더로 전달
2. `.env`: `AUTH_MODE=header`, `TRUSTED_HEADER_NAME=X-Remote-User`, `TRUSTED_PROXY_IPS=<프록시 IP>`
3. 신뢰 프록시가 아닌 곳에서 온 헤더는 무시됩니다. 사용자는 사전에 `create_user.py` 또는 관리자 화면으로 등록(자동 프로비저닝 없음)
4. SAML/OIDC 직접 연동 어댑터는 구현하지 않았습니다(EXTERNAL_INTEGRATION_REQUIRED)

## 5. 모니터링
`/metrics`(Prometheus 형식)는 127.0.0.1 또는 `Authorization: Bearer $METRICS_TOKEN`으로만 접근. NGINX에서 외부 차단.
`/api/health`는 인증 없이 상태만 반환.
