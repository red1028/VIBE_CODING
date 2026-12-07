# W-CONNECT 개발 지침 (AI 코딩 에이전트·개발자 공통)

## 원칙
- **실제 개인정보·사내 주소·비밀키를 코드, 테스트, 문서, Git, 외부 서비스에 넣지 않는다.** 테스트·시연은 가상 데이터만 사용한다.
- 외부 AI API·CDN·텔레메트리·외부 폰트를 쓰지 않는다. 런타임은 오프라인으로 동작해야 한다(모델 자동 다운로드 금지).
- 웹 서버는 **127.0.0.1**에만 바인딩한다(`0.0.0.0`·`localhost` 금지. 컨테이너 내부만 예외, 호스트 공개는 127.0.0.1).
- 가짜 기능 금지: 동작하지 않는 버튼·하드코딩된 결과를 만들지 않는다. 측정하지 않은 수치(시간 절감, 실제 명함 정확도)를 주장하지 않는다.
- 미검증 항목은 문서에 `NOT TESTED`로 표시한다. 테스트 실패를 숨기지 않는다.
- 비공개 데이터는 **존재 여부조차** 타 사용자의 검색·중복 후보·집계·관계망에 노출하지 않는다. 관리자도 예외 아님.
- 회사 EDR 정책: PowerShell(.ps1 포함, `-ExecutionPolicy Bypass` 금지), `python -c`, `python -` 인라인 실행을 쓰지 않는다. 실행기는 .cmd/.sh → Python 파일. Playwright는 `install-deps`·CLI 데몬 정리 시 PowerShell을 호출하므로 `pytest`의 브라우저 실행만 사용한다.
- 커밋·푸시·외부 공개는 사용자 승인 후에만 한다(기관 소스코드 공개 승인 필요).

## 구조
- `app/` FastAPI: `config`(설정·운영 안전장치) `db`(SQLAlchemy 모델) `security`(세션·CSRF·감사·헤더) `core`(권한·필드 필터·버전)
  `imaging`(전처리) `ocr`(로컬 OCR 엔진) `extract`(필드 추출+근거) `llm`(선택적 내부 vLLM) `dedup` `search` `api` `admin` `seed` `main`
- `static/` 빌드 없는 ES 모듈 UI: `js/core.js`(DOM 빌더 `h()`는 textContent만 사용, innerHTML 금지) `main` `pages` `detail` `register` `admin`, `css/app.css`
- `migrations/` Alembic, `scripts/` 실행기·모델·평가·백업·제출, `tests/` pytest + `tests/e2e` Playwright(설치된 Edge)
- 권한 판단은 항상 서버 `core.visible_clause`/`get_visible`/`filter_fields`를 통한다. 보이지 않는 명함은 404.

## 명령
```sh
start-demo.cmd [--reset]                         # 데모 실행 (Windows)
.venv/Scripts/python.exe -m pytest -q            # 전체 테스트 (E2E 포함)
.venv/Scripts/python.exe -m pytest -q tests/test_api.py
.venv/Scripts/python.exe scripts/ocr_eval.py     # OCR 정확도(가상 샘플)
.venv/Scripts/python.exe -m alembic revision --autogenerate -m "..."   # 모델 변경 시
.venv/Scripts/python.exe scripts/make_submission.py                    # 제출 ZIP
py -3.12 scripts/build_portable.py                                     # 휴대용 패키지(Python 동봉, 설치 불필요)
```
- 새 API에는 반드시 **타 사용자 접근 차단 테스트**를 함께 추가한다.
- DB 모델을 바꾸면 Alembic 리비전을 만들고 `tests/test_scripts.py::test_alembic_upgrade_matches_models`로 확인한다.
- CSP가 `script-src 'self'`라 인라인 스크립트·eval 불가(Playwright `wait_for_function`도 차단됨 → selector 대기 사용).
