# 에이전트 작업 지침

[CLAUDE.md](CLAUDE.md)의 원칙·구조·명령을 그대로 따른다. 요약:

- 가상 데이터만 사용. 실제 개인정보·사내 주소·비밀키를 외부 도구 또는 Git에 전달하지 않는다.
- 기존 API 접근권한을 유지하고 모든 신규 API에 타 사용자 접근 차단 테스트를 추가한다.
- 비공개 데이터의 존재 여부조차 타 사용자 검색, 중복 후보, 집계에 노출하지 않는다.
- 운영 외부 연결 금지. 사용자가 승인하지 않은 운영 시스템 연결·배포·저장소 공개 금지.
- 테스트 실패 및 미검증 사항을 `docs/TEST_REPORT.md`, `docs/KNOWN_LIMITATIONS.md`에 명시한다.
- 다음 개발 후보는 [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)의 "후속 과제"를 따른다.
