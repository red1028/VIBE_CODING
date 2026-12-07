# Windows 설치 (DEMO MODE)

검증 환경: Windows 11 Enterprise 10.0.26100, Python 3.12.10, Microsoft Edge.

## 0. 휴대용 패키지 — Python 설치 없이 실행 (권장)
`W-CONNECT_v1.0_Windows_x64_portable.zip`(약 145 MiB)에는 python.org 공식 embeddable Python 3.12.10, 런타임 패키지, 로컬 OCR 모델이 모두 들어 있습니다. 받기: [GitHub Release W-CONNECT-v1.0.0](https://github.com/red1028/VIBE_CODING/releases/tag/W-CONNECT-v1.0.0)
**Python 설치·인터넷·관리자 권한·Docker가 필요 없습니다.**
1. ZIP을 원하는 폴더에 압축 해제
2. `W-CONNECT\start-demo.cmd` 더블클릭 → http://127.0.0.1:8000 접속

동봉된 Python은 `python\python312._pth`로 경로가 고정되어 PC에 설치된 다른 Python·`PYTHONPATH`의 영향을 받지 않습니다.
만들기: 개발 PC에서 `py -3.12 scripts\build_portable.py` (embeddable zip SHA-256 고정 검증, 비밀정보 검사 후 `dist\`에 생성).
검증: 새 폴더에 압축 해제 → PATH에 Python이 없는 상태로 `start-demo.cmd --reset --check` 및 서버 실행 → 로그인·명함 업로드·로컬 OCR(이름·이메일 정확 추출) 확인(2026-12-07).

아래 1~4는 **소스 ZIP**(Python 3.12 필요)으로 실행하는 방법입니다.

## 1. 준비
1. Python 3.12 설치(python.org 설치본, "py launcher" 포함). 확인: 명령 프롬프트에서 `py -3.12 --version`
2. 소스 ZIP(`W-CONNECT-v1.0-festa.zip`)을 원하는 폴더에 압축 해제(경로에 한글이 있어도 동작 확인됨)

## 2. 실행
탐색기에서 `start-demo.cmd` 더블클릭, 또는 명령 프롬프트(cmd):
```bat
cd W-CONNECT
start-demo.cmd
```
최초 실행 시 `.venv` 생성과 패키지 설치(수백 MB 내려받기), OCR 모델(약 13 MB, SHA-256 검증) 준비가 진행됩니다.
"서버 시작" 메시지가 나오면 브라우저에서 http://127.0.0.1:8000 접속 → `ax_a` / `Wconnect-demo-2026!` 로그인.

> **PowerShell은 사용하지 않습니다.** 기관 백신(EDR)이 `.ps1` 실행·`-ExecutionPolicy Bypass`·인라인 스크립트를
> fileless 공격으로 탐지할 수 있어 실행기는 `cmd → Python 파일` 방식만 사용합니다.

## 3. 옵션
| 명령 | 설명 |
|---|---|
| `start-demo.cmd --reset` | 데모 데이터 초기화 후 실행 |
| `start-demo.cmd --no-install` | 설치 단계 생략(두 번째 실행부터 권장) |
| `start-demo.cmd --port 8010` | 포트 변경 |
| `start-demo.cmd --check` | 설치·점검만 |

## 4. 문제 해결
| 증상 | 조치 |
|---|---|
| `py`를 찾을 수 없음 | Python 설치 시 "py launcher" 선택, 또는 `python`이 PATH에 있으면 자동 사용 |
| 패키지 설치 실패(프록시·폐쇄망) | `pip config set global.index-url <내부 저장소>` 또는 [OFFLINE_DEPLOYMENT.md](OFFLINE_DEPLOYMENT.md) |
| OCR 모델 내려받기 실패 | 서버는 OCR 없이 실행됨(직접 입력 가능). 모델 파일을 반입해 `.venv\Scripts\python.exe scripts\fetch_models.py --from <파일>` |
| 포트 사용 중 | `--port 8010` |
| 데이터 초기화 | `start-demo.cmd --reset` 또는 관리자 화면 → 데모 초기화 |

데이터 위치: `demo-data\` (DB·이미지). 삭제하면 다음 실행 시 가상 데이터로 다시 생성됩니다.
