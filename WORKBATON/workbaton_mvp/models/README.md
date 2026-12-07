# 로컬 AI 모델

## 채택 결정: Qwen3.8 4B · Q4_K_M

2026-11-06 사용자 결정에 따라 다음 기본 모델은 **empero-ai/Qwen3.8-4B-Distill-GGUF의 Q4_K_M**으로 전환합니다.

- 배포자: Empero. Qwen 공식 팀의 4B 배포물과 구분합니다.
- 제작자 설명: Qwen3.5-4B 기반으로 Qwen3.8 대형 모델의 답변을 학습한 증류 모델입니다.
- 모델 저장소: https://huggingface.co/empero-ai/Qwen3.8-4B-Distill-GGUF
- 모델 설명: https://huggingface.co/empero-ai/Qwen3.8-4B-Distill
- 파일명: `Qwen3.8-4B-Q4_K_M.gguf`
- 확인한 고정 리비전: `391fc7d103e3942a408def3e4f51c2f85d464417`
- 파일 크기: 2,783,446,304 bytes (약 2.78GB)
- SHA-256: `dec96e8cf2e11b613bb46513dec485377f9ca5a351e71712ee0e244f287c6790`
- 고정 파일 URL: https://huggingface.co/empero-ai/Qwen3.8-4B-Distill-GGUF/resolve/391fc7d103e3942a408def3e4f51c2f85d464417/Qwen3.8-4B-Q4_K_M.gguf
- 제작자 표기 라이선스: Apache-2.0. 배포 전 원문·기반 모델·재배포 고지를 함께 확인합니다.

## 실제 적용 상태와 다음 작업

2026-11-06 Windows에서 모델 다운로드 및 위 SHA-256 검증을 완료했습니다. 기본 모델·준비 스크립트·Windows 패키징을 새 모델로 전환했습니다.

호환 엔진은 공식 llama.cpp **b12140 Windows CPU x64**이며 `vendor/llama/windows-x64-b12140/`에 설치합니다. 이전 b6000 엔진은 보존하되 새 모델 실행에 사용하지 않습니다. 엔진 아카이브도 manifest의 SHA-256으로 검증합니다.

- 실제 Windows CPU 로딩, 합성 문서의 한국어 질의·출처 복원·분류, 모델 재사용과 엔진 종료를 검증했습니다. 재현 명령: `.\.venv\Scripts\python scripts/validate_local_ai.py`. 결과는 `.runtime/qwen38-windows-validation.json`에 저장합니다.
- 모델 저장소는 Apache-2.0을 표기하지만 별도 LICENSE 파일은 없습니다. 고정 모델 카드와 기반 모델의 라이선스 및 출처를 `assets/ai/MODEL-CARD.md`, `LICENSE-model.txt`, `MODEL-NOTICE.txt`에 구분해 보관합니다.
- 광범위한 업무 정확도, Mac용 새 엔진 실구동, Python 없는 오프라인 Windows 배포 검증은 아직 완료하지 않았습니다.

## 폐쇄망 배포 원칙

사용자 요청에 따라 GGUF 모델은 GitHub에 업로드하지 않습니다. 준비·빌드 PC에서 모델·엔진을 확보한 뒤 **전용 Python 런타임·라이브러리·모델·엔진·OCR 자원을 모두 포함한 배포물**을 만듭니다. 최종 폐쇄망 사용자 PC에는 Python 설치·pip·모델 다운로드를 요구하지 않으며 최초 실행부터 인터넷 없이 동작해야 합니다.

## 모델 준비 및 실행 (개발·빌드 PC 전용)

`workbaton_mvp` 폴더에서 개발용 가상환경과 의존성을 설치한 뒤 실행합니다. 이미 해시가 일치하는 모델·엔진 아카이브는 다시 다운로드하지 않습니다.

```powershell
.\.venv\Scripts\python scripts/prepare_local_ai.py --target windows-x64
.\.venv\Scripts\python launch.py
```

- 현재 manifest 모델: `empero-ai/Qwen3.8-4B-Distill-GGUF`, Q4_K_M, 약 2.78GB
- 현재 고정 버전·원본 URL·검증 해시: [manifest.json](../assets/ai/manifest.json)
- 라이선스 출처 구분: [MODEL-NOTICE.txt](../assets/ai/MODEL-NOTICE.txt)

앱과 AI 엔진은 `127.0.0.1`에만 바인딩합니다. 모델은 첫 질문 때 로딩하고 이후 재사용합니다. 개발 이어가기는 [WINDOWS_HANDOFF.md](../WINDOWS_HANDOFF.md)를 확인하세요.
