# 관리자 가이드

관리자(`role=ADMIN`)는 사용자·부서·정책을 관리하지만 **다른 사람의 비공개 명함을 볼 수 없습니다**(목록·검색·집계·이미지 모두 동일 권한 규칙).

| 탭 | 기능 |
|---|---|
| 상태 | 버전·모드·DB 종류·OCR 엔진·LLM 연결·디스크 사용량·사용자/명함/이미지 건수 |
| 사용자 | 생성(초기 비밀번호 정책 검사), 이름·부서·역할·활성 수정, **임시 비밀번호 발급**(1회 표시, 다음 로그인 시 변경 강제), 잠금 해제 |
| 부서 | 생성·이름 변경·비활성. 사용자 부서를 바꾸면 부서 공유 권한이 즉시 새 부서 기준으로 바뀜 |
| 세션 | 활성 세션(최근 활동·IP·브라우저), 사용자별 강제 로그아웃 |
| 감사 로그 | 행위(LOGIN, LOGIN_FAIL, CARD_VIEW, SHARE_CHANGE, MERGE, ADMIN_* 등)·사용자로 검색, 결과(OK/DENY), IP. 비밀번호·토큰은 기록하지 않음 |
| 정책·보존 | 전사 공유 허용 여부, 보존기간(감사 로그 365일, OCR 원문 30일, 알림 90일 기본) 수정, **지금 파기 실행** |
| 데모 | (DEMO MODE만) 데이터 초기화 |

## 계정 운영
- 첫 관리자(운영 모드): `python scripts/create_user.py --username <id> --name <이름> --dept <부서코드> --admin`
- 퇴직·휴직: 사용자 비활성화 → 세션 즉시 무효. 업무 명함은 사전에 인수인계로 이관
- 비밀번호 분실: 임시 비밀번호 발급(관리자 화면에 1회만 표시, 안전한 경로로 전달)

## 백업·복원
```bat
.venv\Scripts\python.exe scripts\backup.py backup --out backups
.venv\Scripts\python.exe scripts\backup.py restore backups\wconnect-YYYYmmdd-HHMMSS.zip   (서버 중지 후)
```
백업 파일에는 개인정보가 들어 있으므로 암호화된 저장소에 두고 접근을 제한합니다. PostgreSQL은 `pg_dump`/`pg_restore`.

## 모니터링
`/api/health`(상태), `/metrics`(Prometheus 형식, 로컬 또는 METRICS_TOKEN). 요청 수·오류·OCR 처리 시간 카운터.
