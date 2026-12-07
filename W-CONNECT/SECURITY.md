# 보안 정책

## 지원 버전
| 버전 | 지원 |
|---|---|
| 1.0.x | ✅ |
| 0.1 | ❌ |

## 취약점 신고
공개 이슈에 올리지 말고 기관 정보보안 담당 부서(내부 메일)로 재현 절차와 영향 범위를 보내 주십시오. 실제 개인정보는 첨부하지 마십시오.

## 보안 설계 요약
- 데이터는 로컬 DB·로컬 폴더에만 저장. 외부 AI API·CDN·텔레메트리 없음. OCR·LLM은 PC 또는 내부 서버에서 실행
- 서버 측 세션(토큰은 HttpOnly·SameSite=Strict 쿠키, DB에는 SHA-256 해시), 유휴 60분·절대 8시간 만료, 로그아웃·비밀번호 변경 시 폐기
- scrypt 비밀번호 해시, 비밀번호 정책(10자·영문·숫자·특수문자), 5회 실패 시 15분 잠금, 로그인·전체 요청 속도 제한
- CSRF: 커스텀 헤더(`X-WC-Request`) + Origin 검사. CSP `default-src 'self'`, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy
- 권한: 모든 조회·수정이 서버의 가시성 조건을 통과해야 하며, 보이지 않는 대상은 404(존재 여부 비노출). 공유된 명함도 필드 그룹 단위로 서버에서 제거 후 전송. 관리자 우회 없음
- 업로드: 시그니처-확장자 일치, 크기(12 MB)·픽셀(4천만)·PDF 쪽수 제한, 무작위 파일명, 경로 조작 차단
- 감사 로그: 로그인·조회·공유·수정·삭제·병합·관리 작업 기록(비밀번호·토큰 미기록)
- 운영 모드: SQLite·데모 계정·비보안 쿠키·HTTP 주소·신뢰 프록시 없는 헤더 SSO를 기동 시 거부

자세한 내용: [docs/PRIVACY_SECURITY.md](docs/PRIVACY_SECURITY.md). 검증 범위와 미검증 항목: [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
