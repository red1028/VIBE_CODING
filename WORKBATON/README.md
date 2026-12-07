# 해빈살려(WORKBATON) v0.5.0 — 출처가 연결된 AI 업무 인수인계 도우미

> 2026 AI 리더스 아카데미 바이브 코딩 페스타 출품작 · 한국서부발전 · 박영기 · **배포 주소: `Local`** (실행한 PC에서 127.0.0.1로만 접속)

> **해**마다 담당자는 바뀌고, **빈**자리엔 파일만 남고, **살**려 달라는 후임자의 외침에, **려**러분, 저희가 왔습니다!
> ‘해빈’은 우리 부서 신입 직원의 이름입니다. 선임이 하던 업무가 신입에게 끊김 없이 이어지기를 바라며 만들었습니다.

전임자의 업무 폴더(한글·PDF·스캔본·엑셀·워드·메일이 섞인 폴더)를 넣으면 **‘이달에 할 일’, ‘협의할 사람’, ‘진행 중인 현안’을 원문 근거와 함께 정리한 인수인계서 초안**을 만들고,
전임자가 검토·수정·확인한 뒤 **서명란이 있는 공무원 인수인계서(HWPX)** 로 후임자에게 전달합니다. 후임자는 화면 오른쪽 **AI 도우미**에게 물어 근거가 붙은 답을 받습니다.
**인터넷·설치·GPU 없이** Windows PC 한 대에서 동작하며, 문서 내용을 외부로 보내지 않습니다.

![해빈살려 첫 화면](docs/screenshots/01_home.png)

## 바로 받기 — 시연영상 · 실행파일

| 구분 | 파일 | 받기 |
|---|---|---|
| **시연영상** (4분 43초, 1080p) | `HaebinSallyeo_demo_video.mp4` (27MB) | **[▶ 보기·내려받기](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_demo_video.mp4)** |
| **실행파일** (Windows 64비트) | `HaebinSallyeo_v0.5.0_Windows_x64.zip` (197MB, AI 모델 제외) | **[⬇ ZIP 내려받기](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip)** · [SHA-256 파일](https://github.com/red1028/VIBE_CODING/releases/download/WORKBATON-v0.5.0/HaebinSallyeo_v0.5.0_Windows_x64.zip.sha256) |
| 릴리스 화면 | 저장소 오른쪽 **Releases → `WORKBATON-v0.5.0`** | [WORKBATON-v0.5.0 열기](https://github.com/red1028/VIBE_CODING/releases/tag/WORKBATON-v0.5.0) |

- 실행파일 SHA-256: `13b9e63098960b61ab20ac9974bb786323b0295f1d13374e488df42b7ae482d7` (197,022,708바이트)
  확인: 명령 프롬프트에서 `certutil -hashfile HaebinSallyeo_v0.5.0_Windows_x64.zip SHA256`
- 시연영상 링크를 누르면 브라우저에 따라 바로 재생되거나 내려받아집니다.

## 1. 실행 환경

| 항목 | 요구 사항 (검증한 환경) |
|---|---|
| OS | Windows 10/11 64비트 (검증: Windows 11 Enterprise 10.0.26100) |
| 설치 | **불필요** — Python·라이브러리·AI 엔진(llama.cpp b12140)·OCR(Tesseract)·HWPX 엔진(kordoc)을 ZIP에 동봉 |
| 메모리·디스크 | RAM 16GB 이상 권장, 여유 디스크 8GB (AI 모델 2.84GB 포함) |
| GPU·네트워크 | GPU 불필요. 인터넷은 AI 모델을 처음 받을 때만(폐쇄망은 USB로 넣기) |
| 브라우저 | Microsoft Edge / Chrome (실행하면 자동으로 열림) |
| 접속 주소 | **http://127.0.0.1:8501** — 실행한 그 PC에서만 접속(외부 접속 불가). 사용 중이면 8502~8510 중 빈 포트 |
| 저장 위치 | `%LOCALAPPDATA%\BRIDGE_AI\WorkBaton\` (다시 실행해도 작업이 이어짐). 넣은 원본 자료는 **읽기만** 함 |

## 2. 설치·실행 (3단계, 설치 없음)

1. 위의 **ZIP 내려받기** → ZIP **전체를 압축 해제**합니다. (실행파일만 따로 복사하면 동작하지 않습니다.)
2. **`WorkBaton.exe`** 를 더블클릭합니다. 실행 창이 열리고 잠시 뒤 브라우저에 해빈살려가 열립니다.
   (Windows 보호 창이 나오면 ‘추가 정보 → 실행’)
3. 첫 화면의 **예시자료로 체험하기**, 또는 **① 자료 넣기 → 폴더째 가져오기**로 ZIP 안의 `모의데이터` 폴더(시연영상과 같은 한글·PDF·스캔본·엑셀·워드·메일 자료)를 넣습니다.

- **AI 모델(처음 한 번):** 왼쪽 **AI 모델 준비·선택 → 인터넷에서 받기**(기본 Gemma 4 E2B, 2.84GB, SHA-256 자동 확인). 인터넷이 안 되는 PC는 아래 6장의 고정 주소에서 받은 파일을 USB로 `models` 폴더에 넣습니다.
- AI 모델이 없어도 문서 읽기·초안·한 장 요약·검색·HWPX 내보내기는 동작합니다(AI 분류·질문 답변만 모델 필요).
- 종료: 실행 창을 닫습니다. 모의데이터는 모두 **가상·합성 자료**이며 실제 업무·개인정보가 아닙니다.

## 3. 화면 미리보기

| 연간 업무 달력 · 한 장 요약 | AI 도우미 (근거가 붙은 답) |
|---|---|
| ![연간 업무 달력](docs/screenshots/02_calendar.png) | ![AI 도우미](docs/screenshots/04_ai_chat.png) |
| 바쁜 달일수록 진하게, ‘이 달 보기’로 그 달 할 일과 근거 | 어느 메뉴에서나 질문 → 근거 번호·원문 보기 |

| 출처 확인 · 인수인계서 내보내기 |
|---|
| ![출처 확인과 HWPX 내보내기](docs/screenshots/05_source_export.png) |
| 근거 번호로 원문 대조(스캔 공문은 OCR 원문), 개인정보를 가린 HWPX·DOCX 내보내기 |

## 4. 주요 기능

- **자료 넣기**: HWP·HWPX·PDF(스캔본은 한국어·영어 OCR)·XLSX·DOCX·PPTX·TXT·MD·**메일(EML, 첨부 포함)**·ZIP을 **폴더째**(하위 폴더 포함) 입력. 원본은 읽기만 함
- **출처가 붙은 초안**: 모든 항목에 **[근거 3]** 같은 번호와 파일·문서 속 위치. 번호로 원문 확인, 내보낸 문서에는 ‘(출처: 파일 · 위치)’
- **한 장 요약**: 기준일의 이달 할 일·협의할 사람과 부서(역할 포함)·진행 중인 현안, **12개월 연간 업무 달력**
- **신뢰도 표시**: 공식 문서·개인 메모·메일 구분, 개인 메모는 ‘공식 확인 필요’, 구버전·날짜 충돌은 ‘확인 필요’
- **전임자 검토**: 초안 편집·저장·**확인 완료**(최종 판단은 사람), 다시 실행해도 복원
- **업무 길잡이**: 후임자의 첫 주 일정·업무별 실행 카드, **문서에 없는 노하우를 묻는 질문**과 전임자 보충 설명(원문과 구분·이력 보관)
- **AI 도우미(채팅)**: 화면 오른쪽 패널에서 어느 메뉴에서나 질문 → 근거 번호가 붙은 답, **근거 검증을 통과한 답만** 표시, 답에 쓴 원문 바로 보기
- **전달**: 공무원 인수인계서 **HWPX**·DOCX(인계자·인수자·확인자 서명란, **개인정보 자동 가림**), 다른 PC에서 이어 쓰는 **인수인계 패키지**
- **도구**: 마감 일정 등록·알림·보고서 초안, **내 PC 파일 찾기**(파일명·본문 검색)
- **기관 설정**: 기관명·부서, **기관 자체 인수인계서 서식(HWPX 견본)**, 업무 분류어, 개인정보 가리기 기본값
- **모델 교체**: Gemma 4 E2B(기본) ↔ HyperCLOVA X SEED ↔ EXAONE, 다른 GGUF, 기관 AI(OpenAI 호환 API)

## 5. 시연 순서 (5분)

1. **자료 넣기:** ① 자료 넣기 → 폴더째 가져오기 → `모의데이터` → **선택한 폴더 읽고 초안 만들기**
2. **확인:** ② 인수인계서 확인·전달 → **한 장 요약**(연간 달력 → 11월 이 달 보기) → **출처 확인**으로 원문 대조
3. **검토:** **내용 확인·수정**에서 고쳐 저장 → 근거 확인 체크 → **확인 완료**
4. **후임자 질문:** 오른쪽 **AI 도우미**에 “11월에 할 일을 알려줘”, “교육 강의실 사용 협조 회신 기한은 언제인가요?” → **근거 원문 보기**
5. **전달:** **HWPX 파일 만들기 → 내려받기** → 한글에서 열어 서명란 확인

## 6. AI 모델 (특정 모델에 묶이지 않음)

| 모델 | 용도 | 구동 확인 (같은 엔진·같은 모의데이터, Windows) |
|---|---|---|
| **Gemma 4 E2B** Q4_0 (기본, Google·Apache-2.0) | 내장 CPU 엔진(llama.cpp b12140), 외부 전송 없음 | 질의응답 10/10 · AI 분류 43건 23초 · 답변 중앙값 2.5초 |
| **HyperCLOVA X SEED 1.5B** Q4_K_M (선택, 네이버) | **AI 모델 준비·선택**에서 라이선스 확인 후 받아 바로 교체 | 질의응답 10/10 · AI 분류 43건 13초 · 답변 중앙값 1.9초 |
| **EXAONE 4.0 1.2B** Q4_K_M (선택, LG·비상업) | 같은 창에서 라이선스 확인 후 교체 | 질의응답 10/10 구동 · 답변 중앙값 7.2초 · 품질은 기본보다 낮음 |
| 다른 GGUF / 기관 AI(OpenAI 호환 API) | `models` 폴더에 넣어 선택 / **AI 상태·설정**에서 주소·모델명·키(키는 저장 안 함) | — |

모델 고정 주소: [Gemma 4 E2B](https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/resolve/63f6c6f23b3e9e5f9737708daec2f88c9ac2e921/gemma-4-E2B-it-Q4_0.gguf) · [HyperCLOVA X SEED 1.5B](https://huggingface.co/naver-ellm/HyperCLOVAX-SEED-Text-Instruct-1.5B-GGUF/resolve/b9bbb68d6635a8b80263bf7165c8b908d64f28de/HyperCLOVAX-SEED-Text-Instruct-1.5B-Q4_K_M.gguf) · [EXAONE 4.0 1.2B](https://huggingface.co/LGAI-EXAONE/EXAONE-4.0-1.2B-GGUF/resolve/162446400ea4596377a3ce1d3ddffa32971af0a6/EXAONE-4.0-1.2B-Q4_K_M.gguf)
(전체 SHA-256: [workbaton_mvp/assets/ai/manifest.json](workbaton_mvp/assets/ai/manifest.json), 구동 기록: [workbaton_mvp/assets/validation/](workbaton_mvp/assets/validation))

## 7. 테스트 · 소스에서 실행 (개발자용)

저장소의 `WORKBATON/workbaton_mvp` 폴더에서 **명령 프롬프트(cmd)** 로 실행합니다(Python 3.12, 처음 준비할 때만 인터넷 필요).

```bat
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\prepare_local_ai.py --target windows-x64
.venv\Scripts\python launch.py
```

- 테스트: `.venv\Scripts\python -m unittest discover -s tests`
- 실행파일 자체 점검: 배포물의 `WorkBaton.exe --self-test 결과.json` (문서·OCR·저장·폴더 선택·화면·모델 목록·AI 답변·분류·엔진 종료 10개 항목)
- 개발 이력·인계: [workbaton_mvp/WORK_LOG.md](workbaton_mvp/WORK_LOG.md), [workbaton_mvp/WINDOWS_HANDOFF.md](workbaton_mvp/WINDOWS_HANDOFF.md)

## 8. 문서

| 문서 | 내용 |
|---|---|
| [제출_바이브코딩페스타_WORKBATON.md](제출_바이브코딩페스타_WORKBATON.md) | 페스타 제출용 작품 설명 |
| [workbaton_mvp/README.md](workbaton_mvp/README.md) | 제품 설명서(설치·기능·LLM 교체·문제 해결·라이선스 전체) |
| [workbaton_mvp/docs/구동안내서.md](workbaton_mvp/docs/구동안내서.md) | 구동 안내서 (배포 ZIP에 PDF 포함) |
| [workbaton_mvp/app/user_manual.md](workbaton_mvp/app/user_manual.md) | 앱 사용 설명서 (앱 왼쪽 **사용 설명서**와 같은 내용) |
| [workbaton_mvp/docs/정식활용_이관안내.md](workbaton_mvp/docs/정식활용_이관안내.md) | 정식활용(정보화사업) 이관 안내 |
| [workbaton_mvp/assets/demo_folder](workbaton_mvp/assets/demo_folder) | 모의데이터(형식 혼합 업무폴더, 모두 가공·합성한 가상 자료) |

## 9. 알려진 제약

- 결과는 **검토 전 초안·후보**입니다. 원문에 없는 내용을 만들지 않으며, 찾지 못했다고 업무가 없다는 뜻은 아닙니다.
- 암호·문서보안(DRM) 문서는 읽지 못합니다(해제한 사본을 넣도록 안내). 스캔본 OCR은 인식 오류가 있을 수 있습니다.
- CPU 전용이라 자료가 많으면 AI 분류에 시간이 걸립니다. 단일 사용자용입니다.
- 개발 PC에서 실행파일 자체 점검 10개 항목을 통과했으며, 별도의 깨끗한 PC에서 완전 오프라인 최초 실행 검증은 아직 하지 못했습니다.

## 10. 라이선스

문서 처리 라이브러리 PyMuPDF는 AGPL-3.0(소스 공개 조건)이며 본 출품작은 소스를 함께 공개합니다.
그 밖의 오픈소스 구성요소와 AI 모델 라이선스는 [workbaton_mvp/THIRD_PARTY_NOTICES.md](workbaton_mvp/THIRD_PARTY_NOTICES.md)를 참고하세요.
