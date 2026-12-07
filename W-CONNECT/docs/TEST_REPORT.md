# 테스트 결과 보고서

- 실행일: 2026-12-07 · 환경: Windows 11 Enterprise 10.0.26100, Python 3.12.10, Microsoft Edge(Playwright 1.65.3 `channel=msedge`), SQLite
- 명령: `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` → `.venv\Scripts\python.exe -m pytest -v`
- 결과: **56개 중 56개 통과, 실패 0, 건너뜀 0** (소요 107초, 시연영상 렌더링과 동시 실행. 54개 시점 단독 실행은 73초)

| 묶음 | 파일 | 개수 | 결과 |
|---|---|---|---|
| API·권한·보안·OCR 통합 | tests/test_api.py | 45 | 45 통과 |
| 운영 스크립트(백업/복원·Alembic·사용자 생성·실행기 ASCII·PowerShell 없음·휴대용 실행기) | tests/test_scripts.py | 5 | 5 통과 |
| 브라우저 E2E(실서버 + Edge) | tests/e2e/test_ui.py | 6 | 6 통과 |

경고 12건: 압축 폭탄 테스트가 의도적으로 발생시키는 Pillow DecompressionBombWarning 등(테스트 대상 동작), 실패 아님.

## 영역별 결과
| 영역 | 검증 내용 | 결과 |
|---|---|---|
| 접근권한 | 부서·선택·전사 공유, 필드 필터링(휴대전화 등 서버 제거), 관리자 열람 차단, 부서 이동 재평가, 비공개 명함의 중복 후보·대시보드·검색·AI 검색 비노출, 타인 이미지·OCR 차단, 교류 기록 공개 범위 | 통과 |
| 보안 | 로그인 실패 메시지 일반화, 5회 잠금, 로그아웃 세션 폐기, 유휴 만료, CSRF 헤더·Origin, 보안 헤더, 비밀번호 정책, 업로드 위조·확장자 불일치·크기·압축 폭탄, 경로 조작, 감사 로그 비밀 미기록, /metrics 접근 제한, 헤더 SSO 신뢰 프록시, 운영 모드 안전장치 | 통과 |
| OCR | 실제 로컬 OCR(PP-OCRv5)로 가상 한국어 명함 인식·필드 추출, 기울어진 명함 외곽 검출, PDF 다중 쪽 | 통과 |
| 데이터 | 버전·변경 이력·수정 충돌 409, 중복 5종, 병합·취소, 인수인계, 즐겨찾기·태그·복사, 보존기간 파기, 삭제 시 파일 파기 | 통과 |
| 운영 | 백업→손상→복원 왕복, Alembic upgrade→check→downgrade→upgrade, 사용자 생성 CLI(약한 비밀번호·중복 거부) | 통과 |
| UI(E2E) | 로그인 실패 안내, **전 메뉴 콘솔 오류 0·가로 스크롤 없음**, 시연 전체 흐름(등록·OCR·중복·새 버전·공유·교류·타 사용자 조회/차단·AI 검색), 모바일 390px·다크 모드, 키보드(스킵 링크) | 통과 |

## OCR 정확도 (scripts/ocr_eval.py → docs/OCR_EVAL.json)
가상(합성) 명함 14장, 정답 88개 필드: **79개 일치(89.8%)**, 총 31.4초(장당 약 2.2초, CPU).
필드별: 이메일 14/14, 휴대전화 13/13, 전화 5/5, 이름 10/14, 기관 9/10, 부서 9/11, 직급 8/9.
실패 9건: 크고 굵은 한글 줄을 인식 모델이 놓침(08·09번 이름, 04번 부서·직급, 07번 기관, 08번 부서·직책), 한글 이름 대신 영문 이름 줄을 이름으로 채택(03·10번).
**실제 명함에 대한 정확도는 측정하지 않았습니다(NOT TESTED).**

## 수동 확인
- `scripts/demo.py --check --reset`(Windows): 환경 점검·설치·모델 확인·DB 초기화 정상
- `start-demo.cmd --check --no-install`를 cmd.exe에서 실행: 정상(PowerShell 미사용)
- **제출 ZIP 깨끗한 설치 검증**: `dist/W-CONNECT-v1.0-festa.zip`을 새 폴더에 풀고 `start-demo.cmd --check --reset`(cmd.exe) 실행 → 새 가상환경 생성·패키지 설치·OCR 모델 내려받기(SHA-256 검증)·DB 초기화 성공 → 같은 폴더에서 `pytest` **53개 통과**. 최종 ZIP(2026-12-07 21시)도 같은 폴더에 다시 풀어(가상환경 재사용) `--reset --check` 후 **56개 통과**
- **휴대용 패키지 검증**: `dist/W-CONNECT_v1.0_Windows_x64_portable.zip`을 새 폴더에 풀고 PATH에 Python이 없는 상태(cmd.exe)로 `start-demo.cmd --reset --check` → 서버 실행 → 로그인·`01_kr_basic.png` 업로드·로컬 OCR(이름·회사·이메일·휴대전화 정확) 통과. 동봉 Python의 `sys.path`가 패키지 내부로만 고정됨을 확인. 발견·수정 결함: embeddable Python에 `venv` 모듈이 없어 실행기가 시작하지 못함 → 필요할 때만 가져오도록 수정, 회귀 테스트 추가
- 이 과정에서 발견·수정한 결함: 한글 주석이 든 `start-demo.cmd`를 cmd.exe가 잘못 해석해 엉뚱한 명령을 실행(빈 폴더 생성) → 실행기를 ASCII 전용으로 바꾸고 회귀 테스트 추가

## NOT TESTED
| 항목 | 사유 |
|---|---|
| Docker 이미지·compose(PostgreSQL·NGINX·vLLM) | 개발 PC에 Docker 없음 |
| PostgreSQL 동작 | DB 서버 없음(Alembic은 SQLite로만 검증) |
| Linux 실행 | Linux 환경 없음 |
| 폐쇄망 `pip --no-index` 설치 | 인터넷망 PC에서만 개발 |
| 실제 SSO 게이트웨이·내부 vLLM·내부 OCR 서버·Tesseract | 기관 시스템·엔진 없음(미연결 시 동작은 테스트됨) |
| 실제 명함 OCR 정확도 | 실제 개인정보 사용 금지 |
| 부하·동시성 성능, 스크린리더 실사용, 기관 보안성 진단 | 미수행 |
| 모바일 실기기 카메라 촬영 | 데스크톱 브라우저 모바일 폭으로만 확인 |

## 전체 테스트 목록 (pytest -v)
```
e2e/test_ui.py::test_login_failure_message PASSED
e2e/test_ui.py::test_ai_assistant_panel PASSED
e2e/test_ui.py::test_all_menus_render_without_errors PASSED
e2e/test_ui.py::test_full_demo_scenario PASSED
e2e/test_ui.py::test_mobile_and_dark_mode PASSED
e2e/test_ui.py::test_keyboard_navigation PASSED
test_api.py::test_login_success_and_me PASSED
test_api.py::test_login_failure_generic_message PASSED
test_api.py::test_lockout_after_repeated_failures PASSED
test_api.py::test_unauthenticated_blocked PASSED
test_api.py::test_logout_revokes_session PASSED
test_api.py::test_session_idle_expiry PASSED
test_api.py::test_csrf_header_and_origin_required PASSED
test_api.py::test_security_headers PASSED
test_api.py::test_password_change_policy PASSED
test_api.py::test_manual_create_update_versions_and_conflict PASSED
test_api.py::test_validation_errors PASSED
test_api.py::test_delete_removes_files PASSED
test_api.py::test_upload_rejects_forged_and_mismatched PASSED
test_api.py::test_upload_size_limit PASSED
test_api.py::test_decompression_bomb_rejected PASSED
test_api.py::test_path_traversal_image_id PASSED
test_api.py::test_pdf_multipage PASSED
test_api.py::test_tilted_card_boundary_detection PASSED
test_api.py::test_real_ocr_korean_card PASSED
test_api.py::test_ocr_other_users_image_blocked PASSED
test_api.py::test_exact_duplicate_by_file_hash PASSED
test_api.py::test_same_person_changed_and_new_version PASSED
test_api.py::test_affiliation_change_and_similar_person PASSED
test_api.py::test_duplicate_check_never_reveals_private_cards PASSED
test_api.py::test_merge_and_undo PASSED
test_api.py::test_department_share_and_field_filtering PASSED
test_api.py::test_selected_share_and_edit_permission PASSED
test_api.py::test_organization_share_and_policy PASSED
test_api.py::test_share_requires_purpose PASSED
test_api.py::test_admin_cannot_read_private_cards PASSED
test_api.py::test_department_change_reevaluates_access PASSED
test_api.py::test_dashboard_excludes_unauthorized PASSED
test_api.py::test_search_chosung_fuzzy_filters PASSED
test_api.py::test_ai_search_with_evidence_and_permissions PASSED
test_api.py::test_interactions_visibility PASSED
test_api.py::test_handover_flow PASSED
test_api.py::test_favorite_copy_and_tags PASSED
test_api.py::test_persons_and_orgs PASSED
test_api.py::test_admin_status_audit_no_secrets PASSED
test_api.py::test_denied_card_view_is_audited_but_indistinguishable PASSED
test_api.py::test_admin_reset_password_and_sessions PASSED
test_api.py::test_retention_run PASSED
test_api.py::test_metrics_endpoint PASSED
test_api.py::test_production_mode_blocks_unsafe_settings PASSED
test_api.py::test_header_sso_only_from_trusted_proxy PASSED
test_scripts.py::test_backup_restore_roundtrip PASSED
test_scripts.py::test_alembic_upgrade_matches_models PASSED
test_scripts.py::test_create_user_cli PASSED
test_scripts.py::test_windows_launcher_is_ascii_and_no_powershell PASSED
test_scripts.py::test_demo_launcher_runs_on_embeddable_python PASSED
```
