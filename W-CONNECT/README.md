# W-CONNECT v1.0 — 사내 AI 명함·업무 인맥관리 플랫폼

> 2026 AI 리더스 아카데미 바이브 코딩 페스타 출품작 · 한국서부발전 · 박영기 · **배포 주소: `Local`** (실행한 PC에서 127.0.0.1로만 접속)

> 받은 명함은 개인 서랍과 휴대전화에 흩어지고, 담당자가 바뀌면 업무 인맥도 함께 사라집니다.
> **W-CONNECT는 명함을 조직의 업무 자산으로 바꿉니다. 담당자는 바뀌어도, 업무 인맥은 이어지도록.**

받은 명함을 **사내 PC 안에서** 촬영·스캔 → 로컬 OCR 인식 → 항목별 근거 확인 → 중복·동일인·소속변경 판별 → 버전 저장하고,
**개인/부서/전사/선택 공유**와 **필드 단위 공개 설정**으로 업무 인맥을 안전하게 공유·검색하며, 인사이동 때 **후임자에게 인수인계**합니다.
화면 오른쪽 **AI 도우미**에게 물으면 내 권한 안의 명함·접촉 이력만 근거로 답합니다.
**외부 AI API·클라우드·CDN·텔레메트리 없이** Windows PC 한 대에서 동작하며, 모든 데이터는 로컬 DB와 로컬 폴더에만 저장됩니다.

![W-CONNECT 대시보드](docs/screenshots/02_dashboard.png)

## 바로 받기 — 시연영상 · 실행파일

| 구분 | 파일 | 받기 |
|---|---|---|
| **시연영상** (4분 16초, 1080p, 한국어 내레이션·자막) | `W-CONNECT_demo_video.mp4` (17MB) | **[▶ 보기·내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_demo_video.mp4)** |
| **실행파일** (Windows 64비트 휴대용, **Python 설치 불필요**) | `W-CONNECT_v1.0_Windows_x64_portable.zip` (145MB, Python·OCR 모델 동봉) | **[⬇ ZIP 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip)** · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_v1.0_Windows_x64_portable.zip.sha256) |
| **설명자료** (5쪽 PDF) | `W-CONNECT_brief.pdf` | [📄 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_brief.pdf) |
| 릴리스 화면 | 저장소 오른쪽 **Releases → `W-CONNECT-v1.0.0`** | [W-CONNECT-v1.0.0 열기](https://github.com/red1028/VIBE_CODING/releases/tag/W-CONNECT-v1.0.0) |

- 실행파일 SHA-256: `4d91755c47259c163cd417eb8a3ad59c4495a47223c82fa1bbbc595f171a8cf7` (151,584,807바이트)
  확인: 명령 프롬프트에서 `certutil -hashfile W-CONNECT_v1.0_Windows_x64_portable.zip SHA256`
- 시연영상 링크를 누르면 브라우저에 따라 바로 재생되거나 내려받아집니다.
- 소스·문서: https://github.com/red1028/VIBE_CODING/tree/main/W-CONNECT

## 1. 실행 환경

| 항목 | 요구 사항 (검증한 환경) |
|---|---|
| OS | Windows 10/11 64비트 (검증: Windows 11 Enterprise 10.0.26100). Linux는 실행 스크립트 제공(미검증) |
| 설치 | **휴대용 패키지는 설치 불필요** — 공식 embeddable Python 3.12.10·라이브러리·로컬 OCR 모델(PP-OCRv5 한국어)을 ZIP에 동봉. 소스 실행은 Python 3.12 |
| 디스크 | 휴대용 패키지 압축 해제 시 약 360MB |
| GPU·네트워크 | GPU 불필요. 휴대용 패키지는 **인터넷 불필요**(소스 실행은 처음 한 번만 패키지·모델 내려받기) |
| 브라우저 | Microsoft Edge / Chrome 최신판 (검증: Edge, 데스크톱·모바일 폭 390px) |
| 접속 주소 | **http://127.0.0.1:8000** — 실행한 그 PC에서만 접속(외부 접속 불가). 바꾸려면 `--port 8010` |
| 저장 위치 | 압축 해제한 폴더의 `demo-data\` (DB·명함 이미지). 지우면 다음 실행 때 가상 데이터로 다시 만듦 |
| 불필요 | Docker, Node.js, 관리자 권한, 외부 클라우드 계정 |

## 2. 설치·실행 (3단계, 설치 없음)

1. 위의 **ZIP 내려받기** → ZIP **전체를 압축 해제**합니다. (일부 파일만 복사하면 동작하지 않습니다.)
2. **`W-CONNECT\start-demo.cmd`** 를 더블클릭합니다. 실행 창에 "서버 시작"이 나오면 준비 완료입니다.
   (Windows 보호 창이 나오면 ‘추가 정보 → 실행’. PowerShell은 사용하지 않습니다)
3. 브라우저에서 **http://127.0.0.1:8000** 에 접속 → 로그인 화면의 **시연 계정 버튼**을 누릅니다.

| 계정 (비밀번호 `Wconnect-demo-2026!`) | 이름 · 부서 | 역할 |
|---|---|---|
| `ax_a` | 김하늘 · AX추진부 | 명함 소유자 — 등록·공유·인수인계 요청 |
| `ax_b` | 이도윤 · AX추진부 | 같은 부서 → 부서 공유 명함 조회 가능(비공개 필드는 숨김) |
| `other_c` | 박서준 · 대외협력부 | 다른 부서 → 차단(존재 여부도 숨김), 지정 공유·인수인계는 받음 |
| `admin` | 시스템관리자 · 경영지원부 | 사용자·감사 로그·정책 관리. **남의 비공개 명함은 관리자도 못 봄** |

- 샘플 명함: `samples\cards\` (가상 명함 14장 + 2쪽 PDF, 정답 `samples\manifest.json`). **모든 인물·회사는 가상 데이터이며, 실제 개인정보를 입력하지 마십시오.**
- 처음 상태로 되돌리기: `start-demo.cmd --reset` · 종료: 실행 창을 닫거나 `Ctrl+C`

### 소스에서 실행 (Python 3.12 필요)

저장소의 `W-CONNECT` 폴더에서 같은 `start-demo.cmd`(Linux: `./start-demo.sh`)를 실행하면 실행기(`scripts/demo.py`)가
환경 점검 → `.venv` 생성 → `requirements.txt` 설치 → OCR 모델 확인(없으면 SHA-256 검증 후 내려받기) → 가상 데이터 DB 생성 → 서버 시작을 순서대로 수행합니다.

| 옵션 | 의미 |
|---|---|
| `--reset` | 데모 데이터를 처음 상태로 초기화 후 실행 |
| `--port 8010` | 포트 변경 |
| `--no-install` | 패키지 설치 단계 생략(재실행 시 빠름) |
| `--check` | 점검·설치만 하고 서버는 띄우지 않음 |

- 휴대용 패키지 직접 만들기: `py -3.12 scripts\build_portable.py` → `dist\W-CONNECT_v1.0_Windows_x64_portable.zip`
- 폐쇄망 PC: [docs/OFFLINE_DEPLOYMENT.md](docs/OFFLINE_DEPLOYMENT.md) (패키지 휠·OCR 모델 반입, `fetch_models.py --from <파일>`)
- 기관 백신(EDR)의 fileless 탐지를 피하려고 `.ps1`·`-ExecutionPolicy Bypass`·인라인 스크립트를 쓰지 않고, `start-demo.cmd` → Python 파일 실행만 사용합니다.

## 3. 화면 미리보기

| 명함 등록 · 로컬 OCR (항목별 근거·신뢰도) | 동일 인물 · 정보 변경 → 새 버전 |
|---|---|
| ![명함 등록과 로컬 OCR](docs/screenshots/03_register_ocr.png) | ![동일 인물 정보 변경 판별](docs/screenshots/05_duplicate_changed.png) |
| PC 안의 OCR로 읽고, 항목마다 근거 줄·신뢰도 표시 → 사람이 검토 후 저장 | 이름·이메일로 동일 인물을 찾고 과장→차장 변경을 짚어 v2로 갱신 |

| 같은 부서 동료 화면 (필드 단위 공개) | AI 도우미 (권한 안의 근거로 답변) |
|---|---|
| ![부서 공유 명함 조회](docs/screenshots/08_shared_view_ax_b.png) | ![AI 도우미](docs/screenshots/16_ai_assistant.png) |
| 휴대전화·원본 이미지는 서버에서 제거되어 내려오지 않음 | 어느 화면에서나 질문 → 근거와 명함 링크가 붙은 답 |

## 4. 주요 기능

- **명함 등록**: JPG/PNG/WebP/PDF(다중 쪽) 업로드·드래그·카메라 촬영(모바일), 다중 일괄 대기열, 앞/뒷면, 자동 외곽 검출·원근 보정·기울기 보정·회전·자르기, 품질 경고
- **로컬 OCR**: PaddleOCR PP-OCRv5 한국어 모델(ONNX)을 PC에서 실행. 필드별 **근거 줄·신뢰도·추출 방식** 표시, 사용자 검토 후 저장
- **중복·동일인**: 파일 해시/지각 해시/이메일/전화/이름+기관으로 `완전 중복 / 동일인·같은 정보 / 동일인·정보 변경 / 소속 변경 / 유사 인물` 판별 → 새 버전·별도 저장·인물 연결·건너뛰기 선택, 병합·**병합 취소**
- **버전·변경 이력**: 명함 정보는 버전으로 쌓이고 필드 단위 변경 이력(승진·이동)을 보존, 이전 버전 복원
- **공유·권한**: PRIVATE / DEPARTMENT / ORGANIZATION / SELECTED + 필드 그룹별 공개(휴대전화·원본 이미지·업무메모는 기본 비공개), 공유 사유 필수, 서버에서 필드 필터링. 볼 수 없는 명함은 **존재 여부도 숨김**
- **검색**: 초성(ㅇㅈㅎ)·부분일치·오타 허용·필터·정렬, **AI 검색**(자연어 → 조건 해석 → 권한 내 결과와 근거·기관별 정리)
- **AI 도우미**: 모든 화면 오른쪽에서 여는 대화형 패널. 질문하면 권한 범위 결과를 근거·명함 링크와 함께 답변(대화는 메모리에만, 저장하지 않음)
- **업무 인맥**: 교류 기록(회의·통화·행사), 인물/기관 보기, 관계망 그래프, 즐겨찾기·태그, 대시보드
- **인수인계**: 후임자·대상 명함·목적을 정해 요청 → 후임자가 수락하면 명함·업무 메모·선택한 접촉 이력이 후임자 명함함에 등록(개인 메모 제외, 휴대전화는 선택 시에만, 원본 보존)
- **관리자**: 사용자·부서·세션·잠금 해제·임시 비밀번호, **감사 로그**(로그인·조회·공유·권한 없는 조회 시도 DENY 기록), 전사 공유 정책, 보존기간·파기, 시스템 상태
- **UI**: 반응형(모바일 슬라이드 메뉴), 다크 모드, 키보드 탐색·스킵 링크·ARIA, 빌드 도구 없는 순수 ES 모듈

## 5. 시연 순서 (5분, 시연영상과 같은 흐름)

1. **등록:** `ax_a` 로그인 → **AI 명함 등록**에서 `04_change_before.png` → **OCR 인식 실행** → 비어 있는 부서·직급 보완 → **검토 완료 · 저장**
2. **중복·변경:** 같은 파일 다시 → **완전 중복**(등록하지 않음) / `05_change_after.png` → **동일 인물 · 정보 변경** → v2 갱신 → 변경 이력 타임라인
3. **공유·인계:** **공유 설정**에서 부서 공유 + 사유 → 교류 기록 → **업무 인수인계**에서 박서준에게 요청
4. **권한:** `ax_b`로 같은 명함(휴대전화 숨김) → `other_c`로 같은 명함(차단) → 초성 `ㅇㅈㅎ` 검색 → 인수인계 **인수 확인**
5. **AI·관리:** **AI 인맥 검색**·오른쪽 **AI 도우미**에 "신재생에너지 분야 협력기관 담당자" → `admin`으로 **감사 로그**(차단 기록 DENY)

자세한 표: [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)

## 6. AI · OCR 모델

| 구성 | 내용 | 상태 |
|---|---|---|
| **로컬 OCR** | PaddleOCR PP-OCRv5 korean mobile 인식 모델(ONNX, Apache-2.0) + RapidOCR 3.10 · ONNX Runtime(CPU). 휴대용 패키지에 동봉 | 가상 명함 14장 88필드 기준 **89.8%** 일치 ([docs/OCR_EVAL.json](docs/OCR_EVAL.json)). 실제 명함 정확도는 측정하지 않음 |
| 모델 출처·검증 | [RapidOCR v3.10.0 배포본](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx), SHA-256 `cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b` (불일치 시 설치 거부) | — |
| **AI 검색·AI 도우미** | 기본은 규칙 기반 해석(키워드·동의어·기간·변경·교류 조건) → 권한 범위 결과와 근거 제시. 화면에 "규칙 기반"으로 표시 | 자동 테스트 통과 |
| 내부 LLM (선택) | `.env`의 `LLM_INTERNAL_URL`·`LLM_MODEL`로 기관 내부 OpenAI 호환 서버(vLLM 등) 연결 시 OCR 결과 구조화·검색 재순위·요약. 권한 범위 후보만 전달 | 실제 서버 연결은 **미검증** |

## 7. 테스트 · 개발자용

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q            # API·권한·보안·OCR·스크립트 + 브라우저 E2E(설치된 Edge 사용)
.venv\Scripts\python.exe scripts\ocr_eval.py     # 가상 명함 OCR 필드 정확도 측정 → docs/OCR_EVAL.json
```

- 결과: **56개 중 56개 통과**(API·권한·보안·OCR 45, 운영 스크립트 5, Edge E2E 6) — 미검증 항목 포함 [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
- 운영(ENTERPRISE MODE): `APP_MODE=production`에서는 SQLite·데모 계정·비보안 쿠키·HTTP 주소를 **기동 단계에서 차단**. PostgreSQL + Alembic + NGINX(TLS) + 선택적 vLLM + 리버스 프록시 SSO 헤더 연동 → [docs/INSTALL_ENTERPRISE.md](docs/INSTALL_ENTERPRISE.md) (Docker/PostgreSQL 구성은 **미검증**: 개발 PC에 Docker 없음)
- 개발 지침: [CLAUDE.md](CLAUDE.md) · [AGENTS.md](AGENTS.md) · 변경 이력: [CHANGELOG.md](CHANGELOG.md)

## 8. 문서

| 문서 | 내용 |
|---|---|
| [docs/FESTA_SUBMISSION.md](docs/FESTA_SUBMISSION.md) · [SUBMISSION.md](SUBMISSION.md) | 페스타 제출용 작품 설명 · 제출 정보 |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) · [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) · [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) | 사용·관리·시연 |
| [docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md) · [docs/INSTALL_LINUX.md](docs/INSTALL_LINUX.md) · [docs/INSTALL_ENTERPRISE.md](docs/INSTALL_ENTERPRISE.md) · [docs/OFFLINE_DEPLOYMENT.md](docs/OFFLINE_DEPLOYMENT.md) | 설치 |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/DATABASE.md](docs/DATABASE.md) · [docs/API_SPEC.md](docs/API_SPEC.md) | 설계 |
| [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md) · [docs/TEST_REPORT.md](docs/TEST_REPORT.md) · [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | 구현 상태·검증 |
| [SECURITY.md](SECURITY.md) · [docs/PRIVACY_SECURITY.md](docs/PRIVACY_SECURITY.md) | 보안·개인정보 |
| [docs/brief/brief.html](docs/brief/brief.html) | 5쪽 설명자료 원본(`scripts/build_brief.py`로 PDF 생성) |

## 9. 라이선스

[LICENSE](LICENSE) 참고(기관 내부 사용, 제3자 구성요소 고지 포함).
