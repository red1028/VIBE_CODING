# Windows VS Code에서 이어서 작업하기

## 최종 사용자 PC는 완전 오프라인

아래 Python·pip·모델 다운로드 명령은 개발·빌드 PC 전용입니다. 폐쇄망 최종 PC는 Python·라이브러리·모델·별도 OCR 프로그램을 설치하거나 다운로드하지 않습니다. 전용 런타임·모든 의존성과 모델·엔진·OCR·화면 자원이 포함된 전체 배포물을 반입해 설치 또는 실행합니다. 최초 실행도 네트워크 없이 동작해야 합니다. Python 없는 깨끗한 Windows에서 실제 전체 기능 검증이 필요하며 아직 완료하지 않았습니다.

## 소스와 Codex

1. Windows VS Code에 OpenAI Codex 확장을 설치하고 같은 ChatGPT 계정으로 로그인합니다. [OpenAI 공식 안내](https://learn.chatgpt.com/docs/codex/ide)
2. GitHub 접근 권한이 있는 계정으로 `https://github.com/red1028/AX-DATA-Team.git`을 clone합니다. 기존 작업 사본이면 로컬 변경을 확인한 뒤 `git pull --ff-only`로 최신 내용을 받습니다.
3. VS Code에서 저장소 폴더를 열고 아래 요청문을 Codex에 전달합니다. 다른 PC에서 현재 대화가 자동으로 나타나는지는 확인되지 않았으므로, 저장소 작업 기록을 기준으로 이어갑니다.

```text
workbaton_mvp/AGENTS.md, WORK_LOG.md, CONTEST_REQUIREMENTS.md,
WINDOWS_HANDOFF.md를 읽고 해빈살려 개발을 이어가 줘.
목표는 세션2 업무바통 제출용 개인 PC 스탠드얼론 제품이며,
Windows x64·RAM 16GB·별도 GPU 없는 환경이야.
먼저 현재 코드의 Windows 실행을 확인하고 미검증 사항부터 진행해 줘.
모델은 GitHub에 올리지 않고 공식 원본을 다운로드해서 사용해.
서버는 127.0.0.1에만 바인딩하고 원본 문서는 변경하지 마.
```

## 개발·빌드 PC의 소스 실행 (PowerShell)

Windows x64용 Python 3.11 이상과 Git이 필요합니다. Python의 SQLite가 FTS5 trigram을 지원해야 하며 지원하지 않으면 파일 검색 DB 초기화 시 안내 오류가 납니다. 현재 독립 설치 프로그램을 검증 완료한 상태는 아닙니다.

저장소의 `workbaton_mvp`에서 실행합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts/prepare_local_ai.py --target windows-x64
.\.venv\Scripts\python launch.py
```

최초 준비는 인터넷이 필요합니다. 준비 스크립트는 공식 llama.cpp b12140 Windows CPU 엔진과 Empero의 Qwen3.8-4B-Q4_K_M 증류 모델을 내려받아 SHA-256을 검사합니다. 엔진은 `vendor/llama/windows-x64-b12140/`, 모델은 `models/Qwen3.8-4B-Q4_K_M.gguf`에 설치합니다. 모델은 약 2.78GB이며 GitHub에는 업로드하지 않습니다. 폐쇄망은 허용된 준비 PC에서 구성 후 반입합니다. 현재 회사 PC에는 Git 설치 없이 압축 해제한 소스와 Python 3.12 가상환경을 사용합니다.

앱은 `http://127.0.0.1:8501`부터 빈 포트를 선택하여 브라우저를 엽니다. 종료는 터미널에서 Ctrl+C를 누릅니다. 모델은 CPU 첫 로딩이 느릴 수 있고 이후에는 상주 엔진을 재사용합니다. 검색 자체는 LLM을 호출하지 않습니다.

OCR은 PyMuPDF에 포함된 Tesseract 엔진과 저장소의 한국어·영어 학습 데이터를 사용하며, 별도 Tesseract 프로그램 설치를 요구하지 않습니다. 이 라이브러리와 데이터를 최종 배포물에 포함해야 합니다. 실제 Windows OCR 구동과 한국어 스캔 정확도 검증은 남아 있습니다.

## 데이터

- `launch.py` 사용: `%LOCALAPPDATA%\BRIDGE_AI\WorkBaton\`의 `bridge.sqlite3`, `file_index.sqlite3`.
- `streamlit run app/main.py` 직접 사용: 기본 `workbaton_mvp/.runtime/`.
- `BRIDGE_DATA_DIR`는 런처의 데이터 폴더를 바꿉니다. 직접 Streamlit 실행 시에는 `BRIDGE_DB_PATH`, `BRIDGE_INDEX_DB_PATH`로 DB 경로를 지정합니다.
- 이번 개발 PC의 두 테스트 DB는 백업 후 초기화했습니다. 사용자 원본 파일은 보존했습니다. DB와 백업은 Git에 없으므로 새 Windows에서는 빈 상태로 시작합니다.
- 기존 Windows DB가 있으면 git pull로 지워지지 않습니다. 초기화가 필요할 때만 앱·워커를 종료하고 실행하세요.

```powershell
.\.venv\Scripts\python scripts/reset_local_data.py --data-dir "$env:LOCALAPPDATA\BRIDGE_AI\WorkBaton" --yes
```

이 명령은 지정 폴더의 두 DB를 `backups/<시각>/`에 먼저 백업하고 빈 스키마로 교체합니다. 백업에도 기존 업무 내용이 있으므로 Git에 추가하지 않습니다. 다른 폴더를 지정했다면 그 경로를 사용하세요.

## 다음 검증

Windows 실제 폴더 선택 창, TXT·MD 본문 검색, LLM 질의·인수인계서 생성·승인 후 복원, 앱 종료 시 엔진 해제부터 확인합니다. 이후 Python 없는 Windows 설치본 검증, 남은 한국어 OCR 정확도 문제, 다른 계열 모델 검증, 제출용 PDF·MP4를 진행합니다. 구체적인 완료·미완료 내역은 WORK_LOG.md에 있습니다.

## 최종 제출 대상

최종 소스·실행파일 등록 대상은 `https://gitlab.aigov.go.kr/AX-DATA-TEAM/bridge.git`입니다. README의 접속 주소·주요 기능·실행·작동 방법을 실제 Windows 결과로 확인하고, 모델·전용 런타임을 포함한 제품 실행 배포물을 이 프로젝트에 함께 등록해야 합니다. 현재 GitHub의 소스·vendor 반영을 최종 제출 완료로 취급하지 않습니다.
