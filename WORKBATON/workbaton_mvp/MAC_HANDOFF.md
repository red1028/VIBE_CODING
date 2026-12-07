# MacBook에서 이어서 작업하기 — 2026-11-06 Windows 인계

## 오늘까지 완료한 내용

- Qwen3.8 4B Q4_K_M 모델로 전환하고 공식 llama.cpp b12140 엔진·모델 해시를 고정했습니다. 화면에는 `내장 AI · sLLM-4B · CPU`로 표시합니다.
- 공공행정 업무 도구 느낌의 남색 메뉴, 밝은 작업 공간, 안내 배너와 바로가기를 적용했습니다. 주요 파일: `app/ui.py`, `app/ui.css`, `app/product.css`, `app/main.py`.
- Windows 개발 환경에서 전체 자동 테스트 72개, 디자인 변경 후 UI 테스트 10개를 통과했습니다. Windows의 실제 모델 질의·출처·분류·재사용·인증·종료도 확인했습니다.
- 첫 Windows 포터블 배포판 **v0.4.0-r1**을 제작했습니다. 실제 EXE의 문서 읽기·출력·저장·OCR·전체 UI·AI 검사, `127.0.0.1` 전용 서버 실행과 ZIP 전체 CRC 검사 4,010개를 통과했습니다.
- 개발 PC의 EXE 검증을 마친 초기 배포판입니다. Python 미설치 별도 Windows에서 인터넷을 끈 최초 실행·업데이트·제거 후 데이터 보존과 상용 재배포 조건 검토는 남아 있습니다.

## 소스 가져오기 — Git 설치 없이 가능

1. GitHub에 로그인하고 `https://github.com/red1028/AX-DATA-Team`을 엽니다. 비공개 저장소입니다.
2. `main` 브랜치에서 **Code → Download ZIP**으로 최신 소스를 받습니다.
3. 기존 Mac 작업 폴더와 별개의 새 폴더에 압축을 풉니다. 기존 `.runtime`, 사용자 DB, 모델과 가상환경은 덮어쓰거나 삭제하지 않습니다.
4. 새 폴더를 개발 도구에서 열고 이 문서와 `AGENTS.md`, `WORK_LOG.md`를 기준으로 이어갑니다.

GitHub 연결 도구를 통해 Git 실행파일 없이 소스를 커밋할 수 있습니다. 연결된 GitHub 계정과 해당 저장소 쓰기 권한이 필요합니다. 로컬 업무 DB·원문·백업·인증정보는 업로드하지 않습니다.

## Mac 개발 실행

Mac의 Python 3.12를 권장합니다. Windows의 `.venv`나 `.exe`는 Mac에서 사용하지 않습니다. 아래는 개발 PC에서 최초 1회 인터넷으로 의존성·엔진·모델을 준비하는 절차이며, 최종 폐쇄망 배포본의 사용자 설치 절차와 구분합니다.

터미널의 작업 위치를 새 소스의 `workbaton_mvp`로 옮긴 뒤 실행합니다.

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/prepare_local_ai.py
.venv/bin/python launch.py
```

- 준비 스크립트가 현재 Python 아키텍처를 확인합니다. Apple Silicon의 arm64 Python은 `macos-arm64`, Intel 또는 Rosetta의 x86_64 Python은 `macos-x64` 엔진을 준비합니다.
- 새 엔진 경로는 `vendor/llama/macos-arm64-b12140/` 또는 `vendor/llama/macos-x64-b12140/`입니다. 예전 b6000 Mac 엔진을 새 모델에 사용하지 않습니다.
- 모델은 `models/Qwen3.8-4B-Q4_K_M.gguf`, 2,783,446,304 bytes입니다. SHA-256은 `dec96e8cf2e11b613bb46513dec485377f9ca5a351e71712ee0e244f287c6790`입니다. 기존 동일 파일이 있으면 복사해 두고 준비 명령으로 해시를 검증할 수 있습니다. 해시가 일치하면 재다운로드하지 않습니다.
- 모든 수신 소켓은 **`127.0.0.1`에만** 바인딩합니다. 앱은 기본 8501, 사용 중이면 8502~8510을 사용합니다. 외부 포트 공개·프록시·터널을 만들지 않습니다.
- 런처의 Mac 데이터 경로: `~/Library/Application Support/BRIDGE_AI/WorkBaton/`. 이전 Mac의 DB가 있으면 런처에서 이어서 읽을 수 있으므로 실행 전 앱을 종료하고 해당 폴더를 백업하세요.
- 별도 시험 데이터로 실행하려면 `BRIDGE_DATA_DIR="$PWD/.runtime/mac-check" .venv/bin/python launch.py`를 사용합니다. 기존 사용자 데이터에 영향을 주지 않습니다.
- 종료는 실행한 터미널에서 Ctrl+C입니다. 브라우저 탭만 닫으면 서버는 계속 실행됩니다.

## Mac에서 가장 먼저 검증할 것

새 모델·엔진의 Mac 실구동은 아직 확인하지 않았습니다. Windows 결과를 Mac 검증 완료로 간주하지 않습니다.

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/validate_local_ai.py
```

실제 모델 검증 결과는 `.runtime/qwen38-macos-validation.json`에 기록합니다. 합성 자료만 사용합니다. 한국어 OCR은 과거 Mac에서 정확도 실패가 있었으므로 새 환경에서도 결과를 확인하고 실패를 숨기거나 테스트를 제거하지 않습니다.

1. 모델 다운로드·해시·엔진 로딩과 한국어 질의·분류·출처 검사.
2. 연속 질문의 모델 재사용, 메모리 비우기, 앱 종료 후 엔진 종료.
3. Mac 폴더 선택 창의 실제 선택·취소와 한글 경로.
4. 새 화면의 실제 브라우저 검수와 좁은 화면 레이아웃. Windows에서는 브라우저 연결 부재로 스크린샷 육안 검수를 하지 못했습니다.
5. 문서 검토·저장·재실행 복원, 내 PC 파일 검색, DOCX 출력.

`app/distribution_check.py`의 EXE 자체 검사는 Windows 배포판용입니다. Mac에서는 위 테스트와 `validate_local_ai.py`를 사용하세요. Windows EXE 재빌드는 Windows에서 수행합니다.

## Windows 배포물 보관 상태

- 회사 PC 로컬 폴더: `workbaton_mvp/releases/BRIDGE_AI_v0.4.0-r1_Windows_x64/`.
- ZIP: `BRIDGE_AI_v0.4.0-r1_Windows_x64.zip`, 2,896,809,859 bytes.
- ZIP SHA-256: `e0abdc0bd6363b5dce4034c8600c5d760d26523c7d0a707dd1124ddffda95bd3`.
- 모델을 포함한 약 2.90GB Windows ZIP과 GGUF 원본은 **GitHub에 업로드하지 않았습니다**. Mac에서 소스를 다운로드한다고 Windows 배포 ZIP까지 내려받는 것은 아닙니다. 사용자 DB·가상환경·로그·백업도 동기화하지 않습니다.
- 모델과 신규 엔진은 고정 URL·해시·준비 스크립트로 재현합니다. 기존 저장소에 있던 예전 vendor 바이너리는 보존합니다.
- 최종 제출 GitLab 업로드는 하지 않았습니다. 제출 안내서·영상·신청서 준비도 별도 남은 과제입니다.

## 이어갈 때 전달할 요청문

```text
MAC_HANDOFF.md, AGENTS.md, WORK_LOG.md를 읽고 BRIDGE AI 작업을 이어가 줘.
Windows 첫 배포판 v0.4.0-r1 제작과 실제 EXE 검증은 끝났어.
내장 모델은 Qwen3.8 4B이고 화면 표시는 sLLM-4B야.
먼저 이 Mac의 Python과 아키텍처를 확인하고 새 엔진 준비·실제 질의·분류·OCR을 검증해 줘.
기존 Mac DB·모델·작업 폴더는 백업하고 보존해 줘.
모든 수신 소켓은 반드시 127.0.0.1로 제한해 줘.
모델·업무 DB·배포 ZIP은 GitHub에 올리지 말고, 소스 변경과 검증 상태만 반영해 줘.
Windows에서 미완료인 별도 오프라인 PC 검증과 Mac 미검증 항목을 구분해서 보고해 줘.
```
