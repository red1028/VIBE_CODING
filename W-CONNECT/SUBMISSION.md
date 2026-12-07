# 제출 정보 — 2026 AI 리더스 아카데미 바이브 코딩 페스타

| 항목 | 내용 |
|---|---|
| 소속기관 | 한국서부발전 |
| 작품명 | W-CONNECT: AI 기반 사내 업무 인맥·명함관리 플랫폼 |
| 배포 주소 | **Local** (사내 PC 127.0.0.1 실행) |
| GitHub 저장소 주소 | https://github.com/red1028/VIBE_CODING/tree/main/W-CONNECT |
| 실행 환경·설치 | [README.md](README.md) §1–2 — Windows, `start-demo.cmd` 더블클릭. 휴대용 패키지는 Python 설치 불필요, 소스 실행은 Python 3.12 |
| 작품 설명(10,000자 이내) | [docs/FESTA_SUBMISSION.md](docs/FESTA_SUBMISSION.md) |
| 설명자료(5쪽 이내 문서) | `dist/W-CONNECT-설명자료.pdf` (원본 `docs/brief/brief.html`) |
| 시연영상(5분 이내, 선택) | `dist/W-CONNECT-시연영상.mp4` (4분 16초, Release에는 [`W-CONNECT_demo_video.mp4`](https://github.com/red1028/VIBE_CODING/releases/download/W-CONNECT-v1.0.0/W-CONNECT_demo_video.mp4)) — 실제 앱 자동 조작 녹화 + 한국어 내레이션(ElevenLabs, 가상 시나리오 문장만 전송)·자막. 이메일로 별도 제출 |
| 시연 순서 | [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) |
| 테스트 결과 | [docs/TEST_REPORT.md](docs/TEST_REPORT.md) |
| 소스코드 ZIP | `dist/W-CONNECT-v1.0-festa.zip` (`scripts/make_submission.py`로 생성, 30 MiB 이하) |
| 휴대용 실행 패키지 | `dist/W-CONNECT_v1.0_Windows_x64_portable.zip` (약 145 MiB, `scripts/build_portable.py`) — 30 MiB 첨부 한도 초과로 [GitHub Release `W-CONNECT-v1.0.0`](https://github.com/red1028/VIBE_CODING/releases/tag/W-CONNECT-v1.0.0)에 등록 |

## 첨부 파일 (최대 10개, 파일당 30 MiB)
1. `W-CONNECT-v1.0-festa.zip` — 전체 소스코드·테스트·가상 샘플·문서·스크린샷 (OCR 모델·DB·가상환경 제외)
2. `W-CONNECT-설명자료.pdf` — 5쪽 설명자료

## 제출 전 확인
- [x] GitHub 저장소 푸시 (2026-12-07, `main`)
- [ ] GitHub Release `W-CONNECT-v1.0.0` 생성 → `dist/release/`의 파일 4개 업로드(휴대용 ZIP·SHA-256·시연영상·설명자료)
- [x] ZIP에 `.env`·DB·실제 명함·내부 주소 없음 (`make_submission.py`가 비밀정보 스캔 후 생성)
- [x] 새 폴더에 ZIP 압축 해제 → `start-demo.cmd` → 로그인 확인 (소스 ZIP·휴대용 패키지 모두)
