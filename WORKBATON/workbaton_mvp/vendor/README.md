# 네이티브 AI 실행 엔진

`llama/windows-x64/`에는 Windows x64 CPU용 llama.cpp b6000의 EXE·DLL·원본 고지가 들어 있습니다. `llama/macos-x64/build/bin/`에는 Intel Mac 개발·검증에 사용한 실행 파일·라이브러리·고지가 있습니다. 두 플랫폼의 실제 파일을 Git에 포함하며, 자리 표시자가 아닙니다.

Windows는 `windows-x64` 파일을 사용합니다. Mac 실행 파일은 Windows에서 사용할 수 없습니다. GPU는 요구하지 않습니다. Windows 아카이브의 공식 원본 SHA-256을 검증했으며, 실제 Windows PC에서의 실행·설치 검증은 남아 있습니다.

고정 버전과 아카이브 해시는 [manifest.json](../assets/ai/manifest.json), 개별 파일 해시는 [ASSETS.json](ASSETS.json), llama.cpp 라이선스는 [LICENSE-llama.txt](../assets/ai/LICENSE-llama.txt)에 있습니다. 각 배포본에 동봉된 제삼자 고지도 유지합니다. 파일 모드는 Git이 보존하는 실행 비트로 기록합니다.

새 기본 모델 Qwen3.8의 엔진은 준비 스크립트로 받은 `llama/windows-x64-b12140/`입니다. 이전 b6000 폴더는 보존하지만 새 모델에는 사용하지 않습니다. 버전과 아카이브 해시는 `assets/ai/manifest.json`이 기준입니다. 기존 `ASSETS.json`은 이전 엔진의 기록이며 새 엔진 검증 기록으로 사용하지 않습니다.

신규 `*-b12140` 엔진 폴더는 로컬 준비 결과물로 Git에서 제외합니다. GitHub의 기존 vendor 파일은 보존하며, 새 엔진은 준비 스크립트가 고정 공식 원본에서 다운로드·검증합니다. Mac에서는 아키텍처에 맞는 `macos-arm64-b12140` 또는 `macos-x64-b12140`을 준비합니다.

모델은 별도 다운로드합니다. [models 안내](../models/README.md)와 [Windows 실행 순서](../WINDOWS_HANDOFF.md)를 확인하세요. Git 다운로드만으로 Python 의존성·모델·OCR까지 설치되지는 않습니다.
