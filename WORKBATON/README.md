# 해빈살려 — 출처가 연결된 업무 인수인계 도우미

**2026 공공 AI 대전환 챌린지 · 세션2 AI 미션 경진대회 · 지정과제 ① 업무바통(인수인계)**
한국서부발전 · 박영기

> **해**마다 담당자는 바뀌고, **빈**자리엔 파일만 남고, **살**려 달라는 후임자의 외침에, **려**러분, 저희가 왔습니다!
전임자의 업무 폴더(한글·PDF·스캔본·엑셀·워드·메일이 섞인 폴더)를 넣으면 **‘이달에 할 일’, ‘협의할 사람’, ‘진행 중인 현안’을 출처와 함께 정리한 인수인계서 초안**을 만들고, 전임자가 검토·수정·확인한 뒤 **서명란이 있는 공무원 인수인계서(HWPX)** 로 후임자에게 전달합니다. 후임자는 전임자 자료를 근거로 질문하고 답을 받습니다.
**인터넷·설치·GPU 없이** Windows PC 한 대에서 동작하며, 모든 결과에 원문 근거 번호가 붙습니다.

> **실행파일(배포 ZIP) 바로 받기:** [HaebinSallyeo_v0.5.0_Windows_x64.zip 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip) (203MB) · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip.sha256) · [릴리스 화면](https://github.com/red1028/VIBE_CODING/releases/tag/WORKBATON-v0.5.0)
> (같은 파일이 저장소 오른쪽 **Releases → WORKBATON-v0.5.0**에도 있습니다. 실행 방법은 아래 3장)
>
> **시연영상(4분 41초):** [HaebinSallyeo_demo_video.mp4 보기·내려받기](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_demo_video.mp4) (35MB)

---

## 1. 접속 주소

| 항목 | 내용 |
|---|---|
| 주소 | **http://127.0.0.1:8501** — `WorkBaton.exe`를 실행하면 브라우저가 자동으로 열립니다 |
| 접속 범위 | 실행한 **그 PC에서만** 접속(127.0.0.1 전용, 외부에서 접속 불가) |
| 포트 사용 중 | 8502~8510 중 빈 포트로 열리며 실행 창에 실제 주소가 표시됩니다 |

## 2. 실행파일 받기 (심사용)

| 항목 | 내용 |
|---|---|
| 바로 받기 | **[ZIP 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip)** · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip.sha256) · [릴리스 화면](https://github.com/red1028/VIBE_CODING/releases/tag/WORKBATON-v0.5.0) |
| 위치 | GitHub 저장소 오른쪽 **Releases → `WORKBATON-v0.5.0`** (https://github.com/red1028/VIBE_CODING/releases) |
| 파일 | **`HaebinSallyeo_v0.5.0_Windows_x64.zip`** (203,124,713바이트, AI 모델 제외) |
| SHA-256 | `f18e928b69a9ac2b4c75a8e9c9fb78eacd5dd42a583d48dd8f481c468b81f9e9` (같은 위치의 `.zip.sha256`) |
| 확인 방법 | `certutil -hashfile HaebinSallyeo_v0.5.0_Windows_x64.zip SHA256` |
| AI 모델 | 처음 한 번 앱의 **AI 모델 준비·선택 → 인터넷에서 받기**(기본 **Gemma 4 E2B**, 2.84GB, SHA-256 자동 확인). 인터넷이 안 되는 PC는 아래 고정 주소에서 받은 파일을 USB로 `models` 폴더에 넣습니다 |

## 3. 실행 방법 (3단계)

1. ZIP **전체를 압축 해제**합니다. (실행파일만 따로 복사하면 동작하지 않습니다.)
2. **`WorkBaton.exe`** 를 더블클릭합니다. 실행 창이 열리고 잠시 뒤 브라우저에 해빈살려가 열립니다.
   (Windows 보호 창이 나오면 ‘추가 정보 → 실행’)
3. 첫 화면의 **예시자료로 체험하기** 또는 **① 자료 넣기 → 폴더째 가져오기**로 배포물의 `모의데이터` 폴더(시연영상과 같은 한글·PDF·스캔본·엑셀·워드·메일 11개)를 넣습니다.

- 실행 환경: Windows 10/11 64비트, 메모리 16GB 이상 권장, 여유 디스크 8GB, GPU·Python·인터넷 불필요(브라우저 Edge/Chrome)
- 종료: 실행 창을 닫습니다. 작업 내용은 `%LOCALAPPDATA%\BRIDGE_AI\WorkBaton\`에 저장되어 다시 실행해도 이어집니다.
- 넣은 원본 자료는 **읽기만 하며 수정·이동·삭제하지 않습니다.**
- AI 모델이 없어도 문서 읽기·초안·한 장 요약·검색·HWPX 내보내기는 동작합니다(AI 분류·질문 답변만 모델 필요).

## 4. 주요 기능

| 과제 기능 | 해빈살려 구현 |
|---|---|
| **기본** 형식이 섞인 자료를 폴더째 입력 | HWP·HWPX·PDF(스캔본은 한국어·영어 OCR)·XLSX·DOCX·PPTX·TXT·MD·**메일(EML, 첨부 포함)**·ZIP, 하위 폴더까지 |
| **기본** 자료 근거로 초안 작성 + 출처 확인 | 모든 항목에 **[근거 3]** 같은 번호와 파일·문서 속 위치. 번호를 누르면 원문 확인. 내보낸 문서에는 ‘(출처: 파일 · 위치)’ |
| **기본** 전임자 검토·수정 | 초안 편집·저장·**확인 완료**, 다시 실행해도 복원, 고친 날짜는 요약에 ‘검토본 정정’으로 반영 |
| 선택 연간 업무 달력 | 한 장 요약의 **12개월 카드 달력**(바쁜 달일수록 진하게) → ‘이 달 보기’로 그 달 할 일과 근거 |
| 선택 R&R·연락망·현안 정리 | **협의할 사람·부서**(역할 포함), **진행 중인 현안**, 일정·현안·담당·절차 분류 |
| 선택 공식 문서·개인 메모 구분, 충돌·불확실 표시 | 자료 구분(공식 문서·개인 메모·메일), 개인 메모·메일 항목은 ‘공식 확인 필요’, 구버전·날짜 충돌은 ‘확인 필요’ |
| 선택 후임자 질문 답변 | 내장 AI가 근거 번호를 붙여 답하고, **근거 검증을 통과한 답만** 표시. 화면 오른쪽 **AI 도우미**(챗봇)에서 어느 메뉴에서나 대화로 질문 |
| 선택 후임자 맞춤 매뉴얼 | 업무 길잡이(이번 주 일정·업무별 실행 카드), **문서에 없는 노하우를 묻는 질문**과 전임자 보충 설명 보관 |
| 전달 | 공무원 인수인계서 **HWPX**·DOCX(인계자·인수자·확인자 서명란, **개인정보 자동 가림**), 다른 PC로 이어 쓰는 **인수인계 패키지** |
| 기관별 설정 | 기관명·부서, **기관 자체 인수인계서 서식(HWPX 견본)**, 업무 분류어, 개인정보 가리기 기본값 |
| 추가 | 일정 등록·마감 알림, **내 PC 파일 찾기**(파일명·본문 검색, 복사본·버전·최신 여부 표시) |

## 5. 핵심 흐름 (시연 순서)

1. **자료 넣기:** ① 자료 넣기 → 폴더째 가져오기 → `모의데이터` 폴더 선택 → **선택한 폴더 읽고 초안 만들기**
2. **확인:** ② 인수인계서 확인·전달 → **한 장 요약**(월별 할 일·협의할 사람·현안, 연간 업무 달력) → **출처 확인**으로 원문 대조
3. **검토·전달:** **내용 확인·수정**에서 고치고 저장·확인 완료 → **자료에 질문하기** 또는 오른쪽 **AI 도우미**로 후임자 질문 → **HWPX 파일 만들기 → 내려받기**

## 6. AI 모델 (특정 모델에 묶이지 않음)

| 모델 | 용도 | 구동 확인 (같은 엔진·같은 모의데이터) |
|---|---|---|
| **Gemma 4 E2B** Q4_0 (기본, Google·Apache-2.0, 공통기반 지원 모델 계열) | 내장 CPU 엔진(llama.cpp b12140), 외부 전송 없음 | 질의응답 10/10 · AI 분류 43건 23초 · 답변 중앙값 2.5초 (Windows) |
| **HyperCLOVA X SEED 1.5B** Q4_K_M (선택, 네이버, 공통기반 지원 모델 계열) | 앱의 **AI 모델 준비·선택**에서 라이선스 확인 후 받아 바로 교체 | 질의응답 10/10 · AI 분류 43건 13초 · 답변 중앙값 1.9초 (Windows) |
| **EXAONE 4.0 1.2B** Q4_K_M (선택, LG, 공통기반 지원 모델 계열·비상업) | 같은 창에서 라이선스 확인 후 받아 교체 | 질의응답 10/10 구동 · 답변 중앙값 7.2초 (Windows) · 답변 품질은 기본 모델보다 낮음 |
| 다른 GGUF 모델 / 기관 AI(OpenAI 호환 API) | `models` 폴더에 넣어 선택 / **AI 상태·설정**에서 주소·모델명·키 입력(키는 저장 안 함) | — |

모델 고정 주소: [Gemma 4 E2B](https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/resolve/63f6c6f23b3e9e5f9737708daec2f88c9ac2e921/gemma-4-E2B-it-Q4_0.gguf) · [HyperCLOVA X SEED 1.5B](https://huggingface.co/naver-ellm/HyperCLOVAX-SEED-Text-Instruct-1.5B-GGUF/resolve/b9bbb68d6635a8b80263bf7165c8b908d64f28de/HyperCLOVAX-SEED-Text-Instruct-1.5B-Q4_K_M.gguf) · [EXAONE 4.0 1.2B](https://huggingface.co/LGAI-EXAONE/EXAONE-4.0-1.2B-GGUF/resolve/162446400ea4596377a3ce1d3ddffa32971af0a6/EXAONE-4.0-1.2B-Q4_K_M.gguf) (전체 SHA-256: `workbaton_mvp/assets/ai/manifest.json`, 구동 기록: `workbaton_mvp/assets/validation/`)

## 7. 제출물·문서

| 문서 | 위치 |
|---|---|
| 제품 설명서 (설치·기능·LLM 교체·문제 해결·라이선스 전체) | [workbaton_mvp/README.md](workbaton_mvp/README.md) |
| 구동 안내서 | [workbaton_mvp/docs/구동안내서.md](workbaton_mvp/docs/구동안내서.md) (배포 ZIP에 PDF 포함) |
| 앱 사용 설명서 | [workbaton_mvp/app/user_manual.md](workbaton_mvp/app/user_manual.md) (앱 왼쪽 **사용 설명서**와 같은 내용) |
| 정식활용(정보화사업) 이관 안내 | [workbaton_mvp/docs/정식활용_이관안내.md](workbaton_mvp/docs/정식활용_이관안내.md) |
| 오픈소스 라이선스 | [workbaton_mvp/THIRD_PARTY_NOTICES.md](workbaton_mvp/THIRD_PARTY_NOTICES.md) |
| 모의데이터 | 배포 ZIP의 `모의데이터/` — 형식 혼합 업무폴더 11개(저장소 [workbaton_mvp/assets/demo_folder](workbaton_mvp/assets/demo_folder)). 모두 가공·합성한 가상 자료 |

## 8. 알려진 제약

- 결과는 **검토 전 초안·후보**입니다. 원문에 없는 내용을 만들지 않으며, 찾지 못했다고 업무가 없다는 뜻은 아닙니다.
- 암호·문서보안(DRM) 문서는 읽지 못합니다(해제한 사본을 넣도록 안내). 스캔본 OCR은 인식 오류가 있을 수 있습니다.
- CPU 전용이라 자료가 많으면 AI 분류에 시간이 걸립니다. 단일 사용자용입니다.
- 개발 PC에서 실행파일 자체 점검 10개(문서·OCR·저장·폴더 선택·화면·모델 목록·AI 답변·분류·엔진 종료)를 통과했으며, 별도의 깨끗한 PC에서 완전 오프라인 최초 실행 검증은 아직 하지 못했습니다.
- 문서 처리 라이브러리 PyMuPDF는 AGPL-3.0(소스 공개 조건)이며 본 출품작은 소스를 함께 등록합니다. 그 밖의 라이선스는 THIRD_PARTY_NOTICES.md에 있습니다.

## 9. 소스에서 실행 (개발자용)

저장소의 `WORKBATON/workbaton_mvp` 폴더에서(Python 3.14, 처음 준비에 인터넷 필요):

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts/prepare_local_ai.py --target windows-x64
.\.venv\Scripts\python launch.py
```

테스트: `.\.venv\Scripts\python -m unittest discover -s tests` (280개). 배포물 빌드: `packaging\build_windows.ps1`.
개발 이력·인계는 [WORK_LOG.md](workbaton_mvp/WORK_LOG.md), [WINDOWS_HANDOFF.md](workbaton_mvp/WINDOWS_HANDOFF.md)에 있습니다.
