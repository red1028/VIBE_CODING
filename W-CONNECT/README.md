# W-CONNECT v0.1 — 폐쇄망 명함관리 개발 기준본

## Windows / VS Code

```powershell
code .
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEMO_PASSWORD = Read-Host '개발용 비밀번호'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

http://127.0.0.1:8000 접속(127.0.0.1 전용, 외부 접속 불가). 계정 demo, demo2 (동일 부서), demo3 (다른 부서). 위에서 입력한 개발용 비밀번호 사용. 기본 DB는 SQLite. 실제 개인정보 입력 금지. 개발 환경에서만 사용.

## Docker / PostgreSQL

`.env.example`을 `.env`로 복사하고 DB_PASSWORD, DEMO_PASSWORD, SESSION_SECRET을 독립적인 임의 값으로 변경한다. DB_PASSWORD는 URL에 안전한 영숫자로 설정한다.

```sh
docker compose up -d --build
docker compose logs -f web
```

http://127.0.0.1:8000 접속(호스트 포트는 compose.yaml에서 127.0.0.1에만 공개). Docker 및 PostgreSQL 실환경 테스트는 미수행. 초기 빌드에는 패키지 및 이미지 반입이 필요하다.

## 폐쇄망 반입

승인된 인터넷 연결 빌드 환경에서 의존성 검토, 취약점 검사, 이미지 빌드를 수행한 다음 아래 명령으로 반입 파일을 생성한다.

```sh
docker compose build
docker compose pull db
docker compose config --images
docker save -o wconnect-images.tar w-connect-web postgres:16
sha256sum wconnect-images.tar > wconnect-images.tar.sha256
```

실제 빌드 이미지 이름이 다른 경우 `docker compose config --images` 결과 사용. 승인된 반입 절차 후 폐쇄망에서:

```sh
sha256sum -c wconnect-images.tar.sha256
docker load -i wconnect-images.tar
docker compose up -d --no-build --pull never
```

## OCR 계약

OCR_INTERNAL_URL은 승인된 내부 HTTP(S) 엔드포인트 전체 주소. multipart 필드 `file`에 JPEG를 전달한다. 응답은 `{"lines":[{"text":"홍길동","confidence":0.95}]}`. 실제 PaddleOCR 서버는 별도 구축/연결해야 한다. LLM_INTERNAL_URL은 내부 OpenAI 호환 `/v1/chat/completions` 전체 주소이며 LLM_MODEL을 설정한다. LLM 추출값은 OCR 원문에 존재하는 문자열만 채택한다. OCR 미설정 시 503을 표시하고 직접 입력 가능하다. 실제 모델 테스트 미수행.

## 테스트

```sh
python -m pip install pytest
python -m pytest -q
```

통합 시나리오 1건 통과: 인증, 등록, 이미지 보호, OCR 미설정, 개인/부서 접근제어, 비공개 전화 검색 차단, 타인 수정 차단, 중복 후보, 버전 충돌, 접촉 기록, 삭제. SQLite 및 설치된 라이브러리 환경에서 실행했다. 고정 버전 전체의 재설치 검증은 미수행.

## 구현 범위 및 운영 금지 조건

현재 개발 기준본이며 운영 승인 제품이 아니다. 사용자별 명함 모델로 격리하고, 중복 후보는 본인 명함에 한정한다. 전사 인물 마스터 및 병합/복구는 후속 단계. 이미지 파일은 EXIF 제거 후 JPEG로 재인코딩하며 원본 바이트는 보관하지 않는다. JPG/PNG/WebP만 지원한다. 앞뒷면, PDF, HEIC, 일괄 등록, 자동 스캐너 연결은 미구현. 모바일은 반응형 웹의 파일 입력으로 촬영 가능하며 Flutter 앱은 미구현.

운영 전 SSO, 세션 폐기, 계정 잠금, 요청 제한, TLS/내부 CA, DB 마이그레이션, 저장 암호화, 이미지 파기 및 고아 파일 정리, 백업/복구, 보존 정책, 감사로그 관리자 UI, 동시 수정 잠금, 공유 정책 검증, 페이지네이션/검색 인덱스, 취약점 검사 및 PostgreSQL 통합 테스트 필수. 현재 삭제는 명함/버전/접촉 레코드 삭제이며 이미지 파일 및 감사 기록은 별도로 남는다. 전사 공유는 기본 비활성화. 실제 사내 보안 및 개인정보 정책을 확인하기 전 활성화하지 말 것.

## 페스타 제출 보완판
`start-demo.ps1`은 Windows 로컬 시연 전용이다. Python 3.12 및 Tesseract(eng, kor)를 사전 설치한다. Tesseract가 PATH에 없으면 TESSERACT_CMD를 지정한다. `LOCAL_OCR=true` 설정 시 내부 OCR URL이 없으면 실제 로컬 OCR을 실행한다. 샘플은 `samples/sample-card.png`. OCR은 라벨 기반 필드와 연락처를 추출하며 결과 검토가 필수다. 기본 테스트에서 OCR 미설정 503을 확인하고 별도 테스트에서 실제 영어 OCR을 검증한다. `SUBMISSION.md` 및 `docs/PRODUCTION_GATES.md` 참조. 이 보완판 역시 운영 승인 제품은 아니다.
