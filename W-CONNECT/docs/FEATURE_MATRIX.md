# 기능 구현 현황

상태: **IMPLEMENTED_AND_TESTED**(자동 테스트로 검증) · **IMPLEMENTED_NOT_TESTED**(구현, 자동 검증 없음) · **PARTIALLY_IMPLEMENTED** · **NOT_IMPLEMENTED** · **EXTERNAL_INTEGRATION_REQUIRED**(기관 시스템 필요)

| 영역 | 기능 | 상태 | 근거(테스트) |
|---|---|---|---|
| 등록 | 이미지·PDF 업로드, 다건 대기열 | IMPLEMENTED_AND_TESTED | test_pdf_multipage, E2E full_demo |
| 등록 | 위조·확장자 불일치·크기·픽셀 폭탄 차단 | IMPLEMENTED_AND_TESTED | test_upload_rejects_forged_and_mismatched, test_upload_size_limit, test_decompression_bomb_rejected |
| 등록 | 외곽 검출·원근/기울기 보정 | IMPLEMENTED_AND_TESTED | test_tilted_card_boundary_detection |
| 등록 | 회전·자르기·재보정, 앞/뒷면 | IMPLEMENTED_NOT_TESTED | UI 수동 확인 |
| 등록 | 모바일 카메라 촬영(`capture`) | IMPLEMENTED_NOT_TESTED | 실기기 미확인 |
| OCR | 로컬 PP-OCRv5 한국어 OCR | IMPLEMENTED_AND_TESTED | test_real_ocr_korean_card, scripts/ocr_eval.py(가상 89.8%) |
| OCR | 필드 추출 + 근거·신뢰도 표시, 검토 후 저장 | IMPLEMENTED_AND_TESTED | E2E full_demo |
| OCR | Tesseract·내부 OCR 서버 엔진 | IMPLEMENTED_NOT_TESTED | 엔진 미설치 |
| AI | 내부 vLLM 구조화·검색 재순위(원문/후보 검증) | EXTERNAL_INTEGRATION_REQUIRED | 미연결 시 규칙 기반으로 동작(테스트됨) |
| 중복 | 완전 중복(파일·지각 해시) | IMPLEMENTED_AND_TESTED | test_exact_duplicate_by_file_hash |
| 중복 | 동일인·정보 변경 → 새 버전 | IMPLEMENTED_AND_TESTED | test_same_person_changed_and_new_version |
| 중복 | 소속 변경·유사 인물 | IMPLEMENTED_AND_TESTED | test_affiliation_change_and_similar_person |
| 중복 | 비공개 명함 비노출 | IMPLEMENTED_AND_TESTED | test_duplicate_check_never_reveals_private_cards |
| 중복 | 병합·병합 취소 | IMPLEMENTED_AND_TESTED | test_merge_and_undo |
| 버전 | 버전·필드 변경 이력·충돌(409)·복원 | IMPLEMENTED_AND_TESTED | test_manual_create_update_versions_and_conflict |
| 공유 | DEPARTMENT + 필드 필터링 | IMPLEMENTED_AND_TESTED | test_department_share_and_field_filtering |
| 공유 | SELECTED + 편집 권한 | IMPLEMENTED_AND_TESTED | test_selected_share_and_edit_permission |
| 공유 | ORGANIZATION + 정책 토글 | IMPLEMENTED_AND_TESTED | test_organization_share_and_policy |
| 공유 | 공유 사유 필수 | IMPLEMENTED_AND_TESTED | test_share_requires_purpose |
| 권한 | 관리자 비공개 열람 불가 | IMPLEMENTED_AND_TESTED | test_admin_cannot_read_private_cards |
| 권한 | 부서 이동 즉시 재평가 | IMPLEMENTED_AND_TESTED | test_department_change_reevaluates_access |
| 권한 | 타 사용자 이미지·OCR 차단, 경로 조작 차단 | IMPLEMENTED_AND_TESTED | test_ocr_other_users_image_blocked, test_path_traversal_image_id |
| 보안 | 로그인·잠금·로그아웃·유휴 만료 | IMPLEMENTED_AND_TESTED | test_login_*, test_lockout_*, test_logout_*, test_session_idle_expiry |
| 보안 | CSRF·보안 헤더·비밀번호 정책 | IMPLEMENTED_AND_TESTED | test_csrf_*, test_security_headers, test_password_change_policy |
| 보안 | 운영 모드 안전장치 | IMPLEMENTED_AND_TESTED | test_production_mode_blocks_unsafe_settings |
| 보안 | 헤더 SSO(신뢰 프록시만) | IMPLEMENTED_AND_TESTED | test_header_sso_only_from_trusted_proxy |
| 보안 | 실제 기관 SSO(SAML/OIDC) | EXTERNAL_INTEGRATION_REQUIRED | 게이트웨이 헤더 방식만 제공 |
| 검색 | 초성·오타·필터 | IMPLEMENTED_AND_TESTED | test_search_chosung_fuzzy_filters |
| 검색 | 자연어 AI 검색(근거·권한) | IMPLEMENTED_AND_TESTED | test_ai_search_with_evidence_and_permissions, E2E |
| 검색 | AI 도우미 패널(모든 화면, 근거·명함 링크, 메모리 전용) | IMPLEMENTED_AND_TESTED | E2E test_ai_assistant_panel (서버 권한 필터는 AI 검색 API 공용) |
| 검색 | 의미 임베딩 검색 | NOT_IMPLEMENTED | 후속 과제 |
| 인맥 | 교류 기록(공개 범위) | IMPLEMENTED_AND_TESTED | test_interactions_visibility |
| 인맥 | 인물·기관 보기 | IMPLEMENTED_AND_TESTED | test_persons_and_orgs |
| 인맥 | 대시보드(권한 범위 집계) | IMPLEMENTED_AND_TESTED | test_dashboard_excludes_unauthorized |
| 인맥 | 관계망 그래프 | IMPLEMENTED_AND_TESTED | E2E all_menus(렌더링·콘솔 오류 0) |
| 인맥 | 즐겨찾기·태그·복사 | IMPLEMENTED_AND_TESTED | test_favorite_copy_and_tags |
| 인수인계 | 요청·수락·거절·사본 생성 | IMPLEMENTED_AND_TESTED | test_handover_flow |
| 관리자 | 사용자·임시 비밀번호·세션 | IMPLEMENTED_AND_TESTED | test_admin_reset_password_and_sessions |
| 관리자 | 감사 로그(비밀 미기록)·상태 | IMPLEMENTED_AND_TESTED | test_admin_status_audit_no_secrets |
| 관리자 | 권한 없는 명함 조회 시도 감사 기록(DENY, 사용자에게는 동일 404) | IMPLEMENTED_AND_TESTED | test_denied_card_view_is_audited_but_indistinguishable |
| 관리자 | 보존기간 파기 | IMPLEMENTED_AND_TESTED | test_retention_run |
| 관리자 | 부서 관리·정책 화면 | IMPLEMENTED_NOT_TESTED | API는 부분 테스트 |
| 운영 | /metrics 접근 제한 | IMPLEMENTED_AND_TESTED | test_metrics_endpoint |
| 운영 | Alembic 마이그레이션 | IMPLEMENTED_AND_TESTED | test_alembic_upgrade_matches_models (SQLite) |
| 운영 | 백업·복원, 사용자 생성 CLI | IMPLEMENTED_AND_TESTED | test_backup_restore_roundtrip, test_create_user_cli |
| 운영 | PostgreSQL | IMPLEMENTED_NOT_TESTED | Docker·PostgreSQL 없음 |
| 운영 | Docker·NGINX TLS·vLLM compose | IMPLEMENTED_NOT_TESTED | Docker 없음 |
| 운영 | 저장 데이터 암호화·키 관리 | NOT_IMPLEMENTED | 디스크/DB 암호화는 기관 인프라 사용 전제 |
| UI | 전 메뉴 렌더링·콘솔 오류 0·가로 스크롤 없음 | IMPLEMENTED_AND_TESTED | E2E all_menus |
| UI | 모바일 폭·다크 모드 | IMPLEMENTED_AND_TESTED | E2E mobile_and_dark_mode |
| UI | 키보드·스킵 링크 | IMPLEMENTED_AND_TESTED | E2E keyboard_navigation |
| UI | 스크린리더·정식 접근성 심사 | NOT_IMPLEMENTED | 미수행 |
| 데모 | 원클릭 실행(cmd, PowerShell 없음)·가상 데이터·초기화 | IMPLEMENTED_AND_TESTED | ZIP 새 폴더 설치 검증(start-demo.cmd --check --reset), test_windows_launcher_is_ascii_and_no_powershell |
| 데모 | 휴대용 패키지(Python 설치 불필요, embeddable Python·패키지·OCR 모델 동봉) | IMPLEMENTED_AND_TESTED | 새 폴더·Python 없는 PATH에서 --reset --check·서버 실행·로그인·OCR 확인, test_demo_launcher_runs_on_embeddable_python |
| 모바일 | 전용 앱 | NOT_IMPLEMENTED | 반응형 웹으로 대체 |
