# W-CONNECT v1.0 — 사내 AI 명함·업무 인맥관리 플랫폼

> 2026 AI 리더스 아카데미 바이브 코딩 페스타 출품작 · **배포 주소: `Local`** (사내 PC에서 127.0.0.1로만 실행)

받은 명함을 **사내 PC 안에서** 촬영·스캔 → 로컬 OCR 인식 → 필드별 근거 확인 → 중복·동일인·소속변경 판별 → 버전 저장하고,
**개인/부서/전사/선택 공유**와 **필드 단위 공개 설정**으로 업무 인맥을 안전하게 공유·검색·인수인계하는 웹 서비스입니다.
외부 AI API·CDN·텔레메트리를 사용하지 않으며, 모든 데이터는 로컬 DB와 로컬 폴더에만 저장됩니다.

> **실행파일(휴대용 패키지) 바로 받기:** [W-CONNECT_v1.0_Windows_x64_portable.zip 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip) (145MB, Python·OCR 모델 동봉) · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip.sha256) · [릴리스 화면](https://github.com/red1028/VIBE_CODING/releases/tag/W-CONNECT-v1.0.0)
> (같은 파일이 저장소 오른쪽 **Releases → W-CONNECT-v1.0.0**에도 있습니다. 실행 방법은 아래 2장)
>
> **시연영상(4분 16초):** [W-CONNECT_demo_video.mp4 보기·내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_demo_video.mp4) (17MB) · **설명자료(5쪽):** [W-CONNECT_brief.pdf](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_brief.pdf)

![대시보드](docs/screenshots/02_dashboard.png)

## 1. 실행 환경

| 항목 | 요구 사항 (검증한 환경) |
|---|---|
| OS | Windows 10/11 (검증: Windows 11 Enterprise 10.0.26100), Linux x86_64 (Rocky/Ubuntu, 스크립트 제공·미검증) |
| Python | 휴대용 패키지: **설치 불필요**(동봉). 소스 실행: **3.12** (검증: 3.12.10, python.org 설치본) |
| 브라우저 | Microsoft Edge / Chrome 최신판 (검증: Edge, 데스크톱·모바일 폭 390px) |
| 디스크·메모리 | 약 600 MB(가상환경 + OCR 모델 13 MB), RAM 2 GB 이상 |
| 네트워크 | **최초 1회만** 패키지·OCR 모델 내려받기(인터넷 또는 내부 저장소). 이후 완전 오프라인 실행 |
| 포트 | `127.0.0.1:8000` (외부 접속 불가) |
| 불필요 | Node.js, Docker, GPU, 외부 클라우드 계정 |

## 2. 설치·실행 (DEMO MODE, 명령 1개 · Docker 불필요)

**방법 A — 휴대용 패키지 (Python 설치 불필요, 권장)**

| 항목 | 내용 |
|---|---|
| 바로 받기 | **[ZIP 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip)** · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip.sha256) · [릴리스 화면](https://github.com/red1028/VIBE_CODING/releases/tag/W-CONNECT-v1.0.0) |
| 위치 | GitHub 저장소 오른쪽 **Releases → `W-CONNECT-v1.0.0`** (https://github.com/red1028/VIBE_CODING/releases) |
| 파일 | **`W-CONNECT_v1.0_Windows_x64_portable.zip`** (약 145MB: 공식 embeddable Python 3.12.10·패키지·OCR 모델 동봉) |
| 확인 방법 | `certutil -hashfile W-CONNECT_v1.0_Windows_x64_portable.zip SHA256` 결과를 `.sha256` 파일과 비교 |
| 실행 | ① ZIP **전체를 압축 해제** → ② `W-CONNECT\start-demo.cmd` 더블클릭 → ③ 브라우저에서 **http://127.0.0.1:8000** 접속 |
| 필요 없음 | Python 설치·인터넷·관리자 권한·Docker·GPU (Windows 보호 창이 나오면 ‘추가 정보 → 실행’) |

직접 만들기: `py -3.12 scripts\build_portable.py` → `dist\W-CONNECT_v1.0_Windows_x64_portable.zip`

**방법 B — 소스 ZIP/저장소 (Python 3.12 필요)**: 최초 실행 시 가상환경·패키지·OCR 모델을 자동 준비합니다.

```bat
rem Windows: 탐색기에서 start-demo.cmd 더블클릭, 또는 명령 프롬프트(cmd)에서
start-demo.cmd
```
> **PowerShell을 쓰지 않습니다.** `.ps1`·`-ExecutionPolicy Bypass`·인라인 스크립트는 기관 백신(EDR)의 fileless 탐지 대상이므로,
> Windows 실행기는 `start-demo.cmd` → `scripts/demo.py`(파일) 실행만 사용합니다.
```sh
# Linux
./start-demo.sh
```

실행기(`scripts/demo.py`)가 순서대로 수행합니다: 환경 점검 → `.venv` 생성 → `requirements.txt` 설치 → OCR 모델 확인(없으면 SHA-256 검증 후 내려받기)
→ 가상 데이터로 DB 생성 → 서버 시작. 브라우저에서 **http://127.0.0.1:8000** 접속.

| 옵션 | 의미 |
|---|---|
| `--reset` | 데모 데이터를 처음 상태로 초기화 후 실행 |
| `--port 8010` | 포트 변경 |
| `--no-install` | 패키지 설치 단계 생략(재실행 시 빠름) |
| `--check` | 점검·설치만 하고 서버는 띄우지 않음 |

### 시연 계정 (모두 가상 인물, 비밀번호 `Wconnect-demo-2026!`)

| 계정 | 이름 | 부서 | 역할 |
|---|---|---|---|
| `admin` | 시스템관리자 | 경영지원부 | 관리자(사용자·감사·정책). **타인 비공개 명함은 관리자도 못 봄** |
| `ax_a` | 김하늘 | AX추진부 | 일반 사용자 A (명함 소유자) |
| `ax_b` | 이도윤 | AX추진부 | 일반 사용자 B (같은 부서 → 부서 공유 조회 가능) |
| `other_c` | 박서준 | 대외협력부 | 일반 사용자 C (다른 부서 → 비공개·부서 공유 접근 차단) |

샘플 명함: `samples/cards/` (가상 명함 14장 + 2쪽 PDF, 정답은 `samples/manifest.json`). **실제 개인정보를 입력하지 마십시오.**
5분 시연 순서는 [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) 참고.

### 오프라인(폐쇄망) PC
인터넷이 되는 PC에서 `pip download -r requirements.txt -d wheels`와 OCR 모델 파일을 받아 반입한 뒤
`pip install --no-index --find-links wheels -r requirements.txt`, `python scripts/fetch_models.py --from <모델파일>` 실행.
자세한 절차: [docs/OFFLINE_DEPLOYMENT.md](docs/OFFLINE_DEPLOYMENT.md)

## 3. 주요 기능

- **명함 등록**: JPG/PNG/WebP/PDF(다중 쪽) 업로드·드래그·카메라 촬영(모바일), 다중 일괄 대기열, 앞/뒷면, 자동 외곽 검출·원근 보정·기울기 보정·회전·자르기, 품질 경고
- **로컬 OCR**: PaddleOCR PP-OCRv5 한국어 모델(ONNX)을 PC에서 실행. 필드별 **근거 줄·신뢰도·추출 방식** 표시, 사용자 검토 후 저장
- **중복·동일인**: 파일 해시/지각 해시/이메일/전화/이름+기관으로 `완전 중복 / 동일인·같은 정보 / 동일인·정보 변경 / 소속 변경 / 유사 인물` 판별 → 새 버전·별도 저장·인물 연결·건너뛰기 선택, 병합·**병합 취소**
- **버전·변경 이력**: 명함 정보는 버전으로 쌓이고 필드 단위 변경 이력(승진·이동)을 보존, 이전 버전 복원
- **공유·권한**: PRIVATE / DEPARTMENT / ORGANIZATION / SELECTED + 필드 그룹별 공개(휴대전화·원본 이미지·업무메모는 기본 비공개), 공유 사유 필수, 서버에서 필드 필터링
- **검색**: 초성(ㄱㄴㄷ)·부분일치·오타 허용·필터·정렬, **AI 검색**(자연어 → 조건 해석 → 권한 내 결과와 근거 제시, 내부 vLLM 연결 시 재순위)
- **AI 도우미**: 모든 화면 오른쪽에서 여는 대화형 패널. 질문하면 권한 범위 결과를 근거·명함 링크와 함께 답변(대화는 메모리에만, 저장하지 않음)
- **업무 인맥**: 교류 기록(회의·통화·행사), 인물/기관 보기, 관계망 그래프, 즐겨찾기·태그, 대시보드
- **인수인계**: 명함 묶음을 후임자에게 이관 요청 → 수락 시 사본 생성(원 소유자 데이터 보존)
- **관리자**: 사용자·부서·세션·잠금 해제·임시 비밀번호, 감사 로그 검색, 전사 공유 정책, 보존기간·파기, 시스템 상태
- **UI**: 반응형(모바일 슬라이드 메뉴), 다크 모드, 키보드 탐색·스킵 링크·ARIA, 빌드 도구 없는 순수 ES 모듈

## 4. 테스트

```bat
..venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q            # API·권한·보안·OCR·스크립트 + 브라우저 E2E(설치된 Edge 사용)
.\.venv\Scripts\python.exe scripts\ocr_eval.py     # 가상 명함 OCR 필드 정확도 측정 → docs/OCR_EVAL.json
```
결과와 미검증 항목: [docs/TEST_REPORT.md](docs/TEST_REPORT.md)

## 5. 운영(ENTERPRISE MODE)

`APP_MODE=production`에서는 SQLite·데모 계정·비보안 쿠키·HTTP 주소를 **기동 단계에서 차단**합니다. PostgreSQL + Alembic + NGINX(TLS) + 선택적 vLLM + 리버스 프록시 SSO 헤더 연동.
[docs/INSTALL_ENTERPRISE.md](docs/INSTALL_ENTERPRISE.md) (Docker/PostgreSQL 구성은 **미검증**: 개발 PC에 Docker 없음)

## 6. 문서

| 문서 | 내용 |
|---|---|
| [SUBMISSION.md](SUBMISSION.md) · [docs/FESTA_SUBMISSION.md](docs/FESTA_SUBMISSION.md) | 페스타 제출 요약 |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) · [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) · [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) | 사용·관리·시연 |
| [docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md) · [docs/INSTALL_LINUX.md](docs/INSTALL_LINUX.md) · [docs/INSTALL_ENTERPRISE.md](docs/INSTALL_ENTERPRISE.md) · [docs/OFFLINE_DEPLOYMENT.md](docs/OFFLINE_DEPLOYMENT.md) | 설치 |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/DATABASE.md](docs/DATABASE.md) · [docs/API_SPEC.md](docs/API_SPEC.md) | 설계 |
| [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md) · [docs/TEST_REPORT.md](docs/TEST_REPORT.md) · [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | 구현 상태·검증 |
| [SECURITY.md](SECURITY.md) · [docs/PRIVACY_SECURITY.md](docs/PRIVACY_SECURITY.md) | 보안·개인정보 |

## 7. 라이선스
[LICENSE](LICENSE) 참고(기관 내부 사용, 제3자 구성요소 고지 포함).
