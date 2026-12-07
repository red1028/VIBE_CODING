# API 명세 (v1.0)

- 기본 경로 `/api`, 관리자 `/api/admin`. 형식 JSON(UTF-8), 업로드는 multipart.
- 인증: 로그인 후 `wc_session` 쿠키(HttpOnly, SameSite=Strict). SSO 모드에서는 신뢰 프록시의 `X-Remote-User` 헤더.
- **상태 변경 요청(POST/PUT/DELETE)은 `X-WC-Request: 1` 헤더 필수**, Origin이 있으면 동일 출처여야 함(CSRF).
- 오류: `{"detail": "메시지"}` — 400 검증, 401 미인증, 403 권한, **404 없음 또는 볼 권한 없음(구분하지 않음)**, 409 수정 충돌, 413 크기 초과, 415 형식, 423 잠금, 429 요청 과다.
- 자동 생성 문서: DEMO MODE에서만 `/api/docs`(OpenAPI). 운영 모드에서는 비활성화되며 본 문서가 기준입니다.

## 인증·사용자
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /public/config | 브랜드·모드·데모 계정 표시 여부 |
| POST | /auth/login | `{username,password}` → 세션 쿠키. 실패 메시지는 계정 존재 여부를 드러내지 않음 |
| POST | /auth/logout | 세션 폐기 |
| GET | /auth/status | 로그인 여부(401 없이) |
| GET | /auth/me | 내 정보·설정 |
| POST | /auth/password | 비밀번호 변경(정책 검사, 다른 세션 폐기) |
| PUT | /preferences | 테마·보기 방식·온보딩 |
| GET | /users | 공유·인수인계 대상 선택용 사용자 목록(최소 정보) |

## 이미지·OCR
| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /images | 파일 업로드(이미지/PDF). PDF는 쪽마다 이미지 생성. 응답: id, 품질 보고, 자동 보정 여부 |
| GET | /images/{id}?variant=thumb\|proc\|original | 소유자 또는 이미지 공개가 허용된 명함 열람자만 |
| POST | /images/{id}/transform | `{rotate, crop, auto}` 재보정 |
| GET | /ocr/engines | 사용 가능한 OCR 엔진·LLM 상태 |
| POST | /images/{id}/ocr | 로컬 OCR + 필드 추출. 응답: fields, evidence(필드별 줄·신뢰도·방식), lines, engine, duration_ms |

## 명함
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /contacts | 검색·필터·정렬·페이지(q, scope=all/mine/shared/favorites, tag, org_id, visibility, sort, page, size) — 초성·오타 허용 |
| POST | /contacts | 생성. `decision`=NEW/SEPARATE/NEW_VERSION/LINK_PERSON, `target_id`, fields, image ids, share 설정 |
| GET | /contacts/{id} | 상세(권한에 따라 필드 제거) |
| PUT | /contacts/{id} | 수정 → 새 버전·변경 이력. `row_version` 불일치 시 409 |
| PUT | /contacts/{id}/share | 공개 범위·필드 그룹·대상자·사유 |
| DELETE | /contacts/{id} | 영구 삭제(이미지 파일 포함) |
| GET | /contacts/{id}/versions | 버전·변경 이력 |
| POST | /contacts/{id}/restore/{version_no} | 이전 버전 내용으로 새 버전 생성 |
| POST | /contacts/{id}/favorite | 즐겨찾기 토글 |
| POST | /contacts/{id}/copy | 공유받은 명함을 내 명함으로 복사(공개 필드만) |
| GET/POST | /contacts/{id}/interactions | 교류 기록 조회·추가 |
| DELETE | /interactions/{id} | 작성자만 삭제 |
| GET | /interactions | 내가 볼 수 있는 교류 기록 타임라인 |

## 중복·병합·인물
| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /duplicates/check | 입력 필드·이미지로 후보 판별(보이는 명함의 공개 필드만 비교) |
| GET | /duplicates | 중복 후보 큐 |
| POST | /duplicates/scan | 내 명함 전체 재검사 |
| POST | /duplicates/{id}/dismiss | 후보 제외 |
| POST | /merges · GET /merges | 내 명함 2건 병합 / 병합 이력 |
| POST | /merges/{id}/undo | 병합 취소(스냅샷 복원) |
| GET | /persons · /persons/{id} | 인물 단위 보기(보이는 명함만 묶음) |
| GET | /organizations | 기관별 인원 |
| GET | /history | 변경 이력 피드(승진·이동 등) |
| GET | /tags | 태그 목록 |

## 검색·분석·협업
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /search/ai?q= | 자연어 검색 → 해석된 조건, 결과별 근거, 기관 묶음, mode(rules/llm) |
| GET | /dashboard | 내 권한 범위 집계 |
| GET | /network | 관계망 그래프(노드·엣지, 권한 범위) |
| POST/GET | /handovers | 인수인계 요청/목록 |
| POST | /handovers/{id}/accept\|reject | 수락 시 받는 사람 소유 사본 생성 |
| GET | /notifications · POST /notifications/read-all | 알림 |

## 관리자 (`role=ADMIN`, 타인 비공개 명함 접근 권한 없음)
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET/POST/PUT | /admin/users[/{id}] | 사용자 조회·생성·수정(부서·역할·활성) |
| POST | /admin/users/{id}/reset-password | 임시 비밀번호 1회 표시, 다음 로그인 시 변경 강제 |
| POST | /admin/users/{id}/unlock | 잠금 해제 |
| GET/POST/PUT | /admin/departments[/{id}] | 부서 |
| GET | /admin/sessions · POST /admin/sessions/revoke-user/{id} | 세션 조회·강제 종료 |
| GET | /admin/status | DB·OCR·LLM·디스크·건수 |
| GET | /admin/audit | 감사 로그(action, actor, page) |
| GET/PUT | /admin/settings | 전사 공유 허용 등 |
| GET/PUT | /admin/retention[/{target}] · POST /admin/retention/run | 보존기간·파기 실행 |
| POST | /admin/demo/reset | DEMO MODE 전용 초기화 |

## 기타
| GET | /api/health | 상태 확인(인증 불필요, 민감정보 없음) |
|---|---|---|
| GET | /metrics | Prometheus 형식. 127.0.0.1 또는 `Authorization: Bearer METRICS_TOKEN` |
