# 아키텍처

```
브라우저(ES 모듈 UI, 빌드 없음)
   │  HTTPS(운영: NGINX TLS) / HTTP 127.0.0.1(데모)
   ▼
FastAPI (app/main.py)  ── Guard 미들웨어: 요청 제한 → CSRF(X-WC-Request+Origin) → 크기 제한 → 보안 헤더
   ├─ api.py    사용자 API (/api/*)          ├─ admin.py 관리자 API (/api/admin/*)
   ├─ security  세션·비밀번호·감사·SSO 헤더   ├─ core     가시성·필드 필터·버전·공유
   ├─ imaging   OpenCV 전처리·PDF·해시        ├─ ocr      rapidocr+ONNX Runtime(PP-OCRv5 한국어) / Tesseract / 내부 OCR
   ├─ extract   규칙 기반 필드 추출+근거      ├─ llm      내부 vLLM(OpenAI 호환, JSON 스키마) — 선택
   ├─ dedup     중복·동일인 판별              └─ search   초성·퍼지·자연어 질의 해석
   ▼
SQLAlchemy 2 ── SQLite(WAL, 데모) / PostgreSQL 16(운영, Alembic)
로컬 파일: DATA_DIR/images (무작위 파일명, 원본/보정본/썸네일)
```

## 명함 등록 흐름
1. `POST /api/images` — 시그니처·크기·픽셀 검사 → PDF는 쪽별 분리 → 외곽 검출·보정 → 해시(sha256·dhash) 저장
2. `POST /api/images/{id}/transform` — 회전·자르기·자동 보정 재적용
3. `POST /api/images/{id}/ocr` — 로컬 OCR → 줄 단위 텍스트·신뢰도 → `extract`가 필드별 값과 근거 생성 → (선택) LLM 구조화 결과는 **OCR 원문에 존재하는 값만** 채택
4. `POST /api/duplicates/check` — 현재 사용자에게 **보이는 명함의 공개 필드만** 비교해 5종 분류
5. `POST /api/contacts` — decision(NEW/SEPARATE/NEW_VERSION/LINK_PERSON)에 따라 Contact·CardVersion·Person 생성/갱신, ChangeHistory 기록

## 권한 모델
- 가시성: 소유자 ∨ (DEPARTMENT ∧ 소유자와 같은 부서) ∨ (SELECTED ∧ 공유 대상) ∨ (ORGANIZATION ∧ 전사 공유 정책 허용)
- 현재 부서 기준으로 매 요청 재평가(부서 이동 시 즉시 반영). 관리자 우회 없음
- 필드 필터: 소유자가 아닌 경우 `share_fields` 그룹이 꺼진 필드는 응답에서 제거. 개인 메모는 소유자 전용
- 편집: 소유자 또는 SELECTED 공유에서 편집 권한을 받은 사용자

## AI 구성
| 기능 | 기본(오프라인) | 선택(내부 서버) |
|---|---|---|
| 문자 인식 | PP-OCRv5 한국어 모바일 모델(ONNX, CPU) | 내부 OCR HTTP 서버 / Tesseract |
| 필드 구조화 | 규칙 기반 + 근거 | vLLM JSON 스키마 출력(원문 대조 검증) |
| 자연어 검색 | 질의 해석(동의어·기간·변경·교류 조건) | vLLM 재순위(후보 집합 내 ID만 허용) |

## 운영 모드 구성
NGINX(TLS, SSO 게이트웨이 헤더) → web(uvicorn, 비루트) → PostgreSQL, 선택 vLLM. [INSTALL_ENTERPRISE.md](INSTALL_ENTERPRISE.md)
