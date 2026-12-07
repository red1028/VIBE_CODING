# 데이터베이스

SQLAlchemy 2 모델: `app/db.py`. 마이그레이션: `migrations/versions/194e84d95ebf_initial_schema_v1_0.py` (Alembic).
시간은 UTC(naive) 저장, 화면은 KST 표시. SQLite는 WAL·외래키 활성화.

| 테이블 | 설명 | 주요 컬럼 |
|---|---|---|
| departments | 부서 | code, name, active |
| users | 사용자 | username, display_name, password_hash(scrypt), department_id, role(USER/ADMIN), is_active, failed_attempts, locked_until, must_change_password, last_login_at |
| sessions | 서버 세션 | id=sha256(token), user_id, last_seen_at, expires_at, revoked_at, ip, user_agent |
| organizations | 기관(정규화 이름으로 묶음) | name, norm_name(unique) |
| persons | 인물(동일인 묶음 키) | id |
| card_images | 명함 이미지 | owner_id, sha256, phash(dhash), width, height, source(UPLOAD/PDF), quality(JSON) |
| contacts | 사용자별 명함(소유·공유) | owner_id, person_id, current_version_id, visibility, share_reason, legal_basis, share_fields(JSON), memo(개인), work_memo(업무), status(ACTIVE/MERGED), merged_into_id, source_contact_id, row_version(낙관적 잠금) |
| card_versions | 명함 내용 버전 | contact_id, version_no, 15개 필드(name…expertise), organization_id, name_norm·mobile_norm·email_norm(인덱스), front/back_image_id, change_type, source(MANUAL/OCR/MERGE/HANDOVER/COPY), created_by |
| change_histories | 필드 변경 이력 | contact_id, version_no, field, old_value, new_value, changed_by |
| share_permissions | SELECTED 공유 대상 | contact_id, user_id, can_edit, granted_by |
| tags / contact_tags / favorites | 태그·즐겨찾기 | tag name, (contact, tag), (user, contact) |
| interaction_logs | 교류 기록 | contact_id, author_id, met_on, place, kind, project, content, follow_up, tags, visibility |
| duplicate_candidates | 중복 후보 큐 | owner_id, contact_id, candidate_id, score, classification, reasons, status(OPEN/…), resolved_at |
| merge_histories | 병합·취소 | user_id, target_id, source_id, snapshot(JSON), undone_at |
| ocr_jobs | OCR 실행 기록 | user_id, image_id, engine, status, duration_ms, raw_text, lines, extracted, llm_status, error |
| audit_logs | 감사 로그 | actor_id, action, target_type, target_id, result(OK/DENY), ip, detail |
| notifications | 알림 | user_id, kind, message, link, read_at |
| user_preferences | 개인 설정 | theme, view_mode, recent_searches, onboarded |
| handovers / handover_items | 인수인계 | from/to_user_id, purpose, handover_date, include_mobile, status(PENDING/ACCEPTED/REJECTED), decided_at / contact_id, new_contact_id |
| retention_policies | 보존기간 | target(AUDIT_LOG 365일 / OCR_RAW 30일 / NOTIFICATION 90일), days, enabled, last_run_at |
| system_settings | 런타임 정책(key/value) | 전사 공유 허용 등 |

### 설계 포인트
- **Person / Contact / CardVersion 분리**: 같은 인물을 여러 직원이 각자 소유(Contact)해도 Person으로 묶이고, 명함 내용 변경은 버전으로 누적. 동시 수정은 row_version으로 충돌(409) 감지
- **삭제**: 명함 삭제는 즉시 영구 삭제(버전·이력·이미지 파일 포함), 감사 로그에 기록. OCR 원문·감사 로그·알림은 보존기간 정책으로 파기
- **인덱스**: 소유자·가시성·인물·부서·공유 대상 등 권한 조건 컬럼에 인덱스
- **스키마 검증**: `tests/test_scripts.py::test_alembic_upgrade_matches_models` 가 upgrade→`alembic check`(모델과 차이 없음)→downgrade→upgrade 확인
