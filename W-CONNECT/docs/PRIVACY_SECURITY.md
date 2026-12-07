# 개인정보·보안 설계

## 1. 처리하는 개인정보
| 항목 | 출처 | 기본 공개 |
|---|---|---|
| 이름·기관·부서·직급·직책·주소·웹사이트 | 명함 | 공유 시 공개 |
| 사무실 전화·팩스·이메일 | 명함 | 공유 시 공개(그룹별 해제 가능) |
| **휴대전화** | 명함 | **비공개**(그룹 선택 시만) |
| **원본 이미지** | 촬영·스캔 | **비공개** |
| 개인 메모 | 사용자 | 소유자 전용(공유 불가) |
| 업무 메모·교류 기록 | 사용자 | **비공개**(그룹 선택 시만) |
| 직원 계정(사번·이름·부서), 접속 IP | 시스템 | 관리자·감사 목적 |

## 2. 원칙과 구현
| 원칙 | 구현 | 검증 |
|---|---|---|
| 외부 전송 금지 | OCR·추출·검색을 PC/내부 서버에서 수행. 외부 AI API·CDN·폰트·텔레메트리 없음. CSP `default-src 'self'` | 코드 검토, E2E 콘솔 오류 0 |
| 최소 공개 | 기본 비공개, 필드 그룹 공개, 서버 측 필드 제거 | `test_department_share_and_field_filtering` |
| 존재 비노출 | 권한 없는 명함은 404, 검색·중복 후보·집계·관계망·인물 보기에서 제외 | `test_duplicate_check_never_reveals_private_cards`, `test_dashboard_excludes_unauthorized` |
| 관리자 권한 분리 | 관리자에게 명함 우회 열람 없음 | `test_admin_cannot_read_private_cards` |
| 목적 명시 | 공유 시 사유 필수, 법적 근거 기록, 감사 로그 | `test_share_requires_purpose` |
| 보존·파기 | 명함 삭제 시 이미지 파일까지 즉시 삭제, OCR 원문·감사·알림 보존기간 파기 | `test_delete_removes_files`, `test_retention_run` |
| 추적성 | 로그인·조회·이미지 열람·공유·수정·삭제·병합·관리 작업 감사 | `test_admin_status_audit_no_secrets` |
| AI 결과 검증 | LLM 추출값은 OCR 원문에 있는 문자열만 채택, LLM 순위는 권한 내 후보 ID만 허용 | 코드(`app/llm.py`) — 실제 vLLM 연동 NOT TESTED |

## 3. 위협과 대응
| 위협 | 대응 |
|---|---|
| 세션 탈취 | HttpOnly·SameSite=Strict(운영 Secure) 쿠키, 토큰 해시 저장, 유휴·절대 만료, 로그아웃·비밀번호 변경 시 폐기 |
| 무차별 대입 | 5회 실패 15분 잠금, 로그인 요청 속도 제한, 계정 존재 여부를 드러내지 않는 오류 메시지 |
| CSRF | `X-WC-Request` 헤더 + Origin 검사 |
| XSS | DOM 생성 시 textContent만 사용(innerHTML 없음), CSP로 인라인 스크립트 차단 |
| 악성 업로드 | 시그니처·확장자 일치, 12 MB·4천만 픽셀·PDF 10쪽 제한, 디코딩 실패 거부, 무작위 저장 파일명 |
| 경로 조작 | 이미지 ID 형식 검증, 파일 경로는 DB 값만 사용 |
| 권한 상승 | 모든 API에서 서버 권한 검사, 부서 이동 즉시 재평가, 관리자 API는 role 검사 |
| 운영 오설정 | production 모드 안전장치(SQLite·데모 계정·HTTP·비보안 쿠키 거부) |
| 클릭재킹 | X-Frame-Options DENY, frame-ancestors 'none' |

## 4. 도입 전 기관 확인 필요 (EXTERNAL_INTEGRATION_REQUIRED)
개인정보 처리 근거·처리방침 고지, 개인정보 영향평가 필요성, 보존기간 확정, 저장 데이터 암호화(DB·디스크) 방식, 기관 SSO 연동 규격,
보안성 검토(취약점 진단), 모바일 접속 정책.
