# 제3자 구성요소 고지 (Third-Party Notices)

생성일: 2026-11-11 · 생성 스크립트: `scripts/third_party_notices.py` · 생성 환경: Python 3.14.10 (win32)

> 이 목록은 생성 환경에 설치된 패키지 메타데이터와 배포 자원 파일에서 자동으로 만든 것입니다. 최종 배포판은 Windows 빌드 환경에서 다시 생성해 함께 배포합니다. 법률 검토를 대신하지 않습니다.

## 확인이 필요한 라이선스

다음 구성요소는 배포 시 소스 제공 등 추가 의무가 있을 수 있는 라이선스를 표시합니다. 배포 전 담당 부서의 검토가 필요합니다.

- **certifi** 2026.10.23 — Mozilla Public License 2.0 (MPL 2.0)
- **pymupdf** 1.28.2 — Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License
- **jszip** 3.10.2 — (MIT OR GPL-3.0-or-later)

## 내장 AI·엔진·OCR·한글 문서 처리

| 구성요소 | 버전·파일 | 라이선스 | 원문 |
|---|---|---|---|
| Gemma 4 E2B it GGUF (Google, ggml-org 변환) · 기본 모델 | gemma-4-E2B-it-Q4_0.gguf | Apache-2.0 | `assets/ai/LICENSE-model.txt`, `assets/ai/MODEL-CARD.md` |
| HyperCLOVA X SEED 1.5B GGUF (NAVER, naver-ellm 변환) · 선택 모델(사용자가 받음) | HyperCLOVAX-SEED-Text-Instruct-1.5B-Q4_K_M.gguf | HyperCLOVA X SEED Model License | 앱의 모델 창에 원문 주소 표시(받기 전 동의) |
| EXAONE 4.0 1.2B GGUF (LG AI연구원) · 선택 모델(사용자가 받음) | EXAONE-4.0-1.2B-Q4_K_M.gguf | EXAONE AI Model License 1.2 - NC(비상업) | 앱의 모델 창에 원문 주소 표시(받기 전 동의) |
| llama.cpp (ggml) | b12140 CPU | MIT | `assets/ai/LICENSE-llama.txt`, `vendor/llama/*/LICENSE*` |
| Tesseract tessdata_fast (kor, eng) | traineddata | Apache-2.0 | `assets/ocr/LICENSE` |
| kordoc | 4.24.47 | MIT | `assets/kordoc/node_modules/kordoc/LICENSE` |
| Node.js 런타임 | kordoc 실행용 | Node.js 라이선스(MIT 및 포함 구성요소) | `assets/kordoc/NODE-LICENSE.txt` |

## Python 패키지

| 패키지 | 버전 | 라이선스 |
|---|---|---|
| altair | 6.3.0 | BSD License |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.10.23 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| defusedxml | 0.7.1 | Python Software Foundation License |
| et_xmlfile | 2.0.0 | MIT License |
| exceptiongroup | (설치되지 않음) | 확인 필요 |
| h11 | 0.16.0 | MIT License |
| idna | 3.20 | BSD-3-Clause |
| itsdangerous | 2.2.0 | BSD License |
| Jinja2 | 3.1.6 | BSD License |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| lxml | 6.1.3 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| narwhals | 2.28.0 | MIT |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| olefile | 0.47 | BSD License |
| openpyxl | 3.1.5 | MIT License |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.1 | BSD-3-Clause |
| pillow | 13.0.0 | MIT-CMU |
| protobuf | 7.36.2 | 3-Clause BSD License |
| pyarrow | 26.0.1 | Apache-2.0 |
| pydeck | 0.9.3 | Apache License 2.0 |
| pymupdf | 1.28.2 | Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT License |
| python-multipart | 0.0.33 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache Software License |
| rpds-py | 2026.9.1 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| streamlit | 1.67.0 | Apache-2.0 |
| truststore | 0.10.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| watchdog | 7.1.0 | Apache-2.0 |
| websockets | 17.4 | BSD-3-Clause |

## kordoc 실행 의존성 (Node)

| 패키지 | 버전 | 라이선스 |
|---|---|---|
| @hono/node-server | 2.1.6 | MIT |
| @modelcontextprotocol/sdk | 1.32.2 | MIT |
| @xmldom/xmldom | 0.9.12 | MIT |
| accepts | 2.0.0 | MIT |
| adler-32 | 1.3.1 | Apache-2.0 |
| ajv | 8.20.0 | MIT |
| ajv-formats | 3.0.1 | MIT |
| argparse | 2.0.1 | Python-2.0 |
| body-parser | 2.4.0 | MIT |
| bytes | 3.1.2 | MIT |
| call-bind-apply-helpers | 1.0.2 | MIT |
| call-bound | 1.0.4 | MIT |
| cfb | 1.2.2 | Apache-2.0 |
| commander | 13.1.0 | MIT |
| content-disposition | 2.0.1 | MIT |
| content-type | 1.0.5 | MIT |
| content-type | 2.1.0 | MIT |
| content-type | 2.1.0 | MIT |
| content-type | 2.1.0 | MIT |
| content-type | 2.1.0 | MIT |
| cookie | 0.7.2 | MIT |
| cookie-signature | 1.2.2 | MIT |
| core-util-is | 1.0.3 | MIT |
| cors | 2.8.6 | MIT |
| crc-32 | 1.2.2 | Apache-2.0 |
| cross-spawn | 7.0.6 | MIT |
| debug | 4.4.3 | MIT |
| depd | 2.0.0 | MIT |
| dunder-proto | 1.0.1 | MIT |
| ee-first | 1.1.1 | MIT |
| encodeurl | 2.0.1 | MIT |
| entities | 4.5.0 | BSD-2-Clause |
| es-define-property | 1.0.1 | MIT |
| es-errors | 1.3.0 | MIT |
| es-object-atoms | 1.1.2 | MIT |
| escape-html | 1.0.3 | MIT |
| etag | 1.8.1 | MIT |
| eventsource | 3.0.7 | MIT |
| eventsource-parser | 3.1.1 | MIT |
| express | 5.3.0 | MIT |
| express-rate-limit | 8.7.3 | MIT |
| fast-deep-equal | 3.1.3 | MIT |
| fast-uri | 3.1.9 | BSD-3-Clause |
| finalhandler | 2.1.1 | MIT |
| forwarded | 0.2.0 | MIT |
| fresh | 2.0.0 | MIT |
| function-bind | 1.1.2 | MIT |
| get-intrinsic | 1.3.0 | MIT |
| get-proto | 1.0.1 | MIT |
| gopd | 1.2.0 | MIT |
| has-symbols | 1.1.0 | MIT |
| hasown | 2.0.4 | MIT |
| hono | 4.13.16 | MIT |
| http-errors | 2.0.1 | MIT |
| iconv-lite | 0.7.3 | MIT |
| immediate | 3.0.6 | MIT |
| inherits | 2.0.4 | ISC |
| ip-address | 10.7.6 | MIT |
| ipaddr.js | 1.9.1 | MIT |
| is-promise | 4.0.0 | MIT |
| isarray | 1.0.0 | MIT |
| isexe | 2.0.0 | ISC |
| jose | 6.2.15 | MIT |
| json-schema-traverse | 1.0.0 | MIT |
| json-schema-typed | 8.0.2 | BSD-2-Clause |
| jszip | 3.10.2 | (MIT OR GPL-3.0-or-later) |
| kordoc | 4.24.47 | MIT |
| lie | 3.3.0 | MIT |
| linkify-it | 5.0.2 | MIT |
| markdown-it | 14.3.3 | MIT |
| math-intrinsics | 1.1.0 | MIT |
| mdurl | 2.1.0 | MIT |
| media-typer | 1.1.1 | MIT |
| merge-descriptors | 2.0.0 | MIT |
| mime-db | 1.54.0 | MIT |
| mime-types | 3.0.2 | MIT |
| ms | 2.1.3 | MIT |
| negotiator | 1.1.0 | MIT |
| object-assign | 4.1.1 | MIT |
| object-inspect | 1.13.4 | MIT |
| on-finished | 2.4.2 | MIT |
| once | 1.4.0 | ISC |
| pako | 1.0.11 | (MIT AND Zlib) |
| parseurl | 1.3.3 | MIT |
| path-key | 3.1.1 | MIT |
| path-to-regexp | 8.4.2 | MIT |
| pkce-challenge | 5.0.1 | MIT |
| process-nextick-args | 2.0.1 | MIT |
| proxy-addr | 2.0.8 | MIT |
| punycode.js | 2.3.1 | MIT |
| qs | 6.17.1 | BSD-3-Clause |
| range-parser | 1.3.0 | MIT |
| raw-body | 3.0.2 | MIT |
| readable-stream | 2.3.8 | MIT |
| require-from-string | 2.0.2 | MIT |
| router | 2.2.0 | MIT |
| safe-buffer | 5.1.2 | MIT |
| safer-buffer | 2.1.2 | MIT |
| send | 1.2.1 | MIT |
| serve-static | 2.2.1 | MIT |
| setimmediate | 1.0.5 | MIT |
| setprototypeof | 1.2.0 | ISC |
| shebang-command | 2.0.0 | MIT |
| shebang-regex | 3.0.0 | MIT |
| side-channel | 1.1.1 | MIT |
| side-channel-list | 1.0.1 | MIT |
| side-channel-map | 1.0.1 | MIT |
| side-channel-weakmap | 1.0.2 | MIT |
| statuses | 2.0.2 | MIT |
| string_decoder | 1.1.1 | MIT |
| toidentifier | 1.0.1 | MIT |
| type-is | 2.1.0 | MIT |
| uc.micro | 2.1.0 | MIT |
| unpipe | 1.0.0 | MIT |
| util-deprecate | 1.0.2 | MIT |
| vary | 1.1.2 | MIT |
| which | 2.0.2 | ISC |
| wrappy | 1.0.2 | ISC |
| zod | 4.6.7 | MIT |
| zod-to-json-schema | 3.25.2 | ISC |
