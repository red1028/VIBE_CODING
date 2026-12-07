# 오프라인(폐쇄망) 반입·설치

W-CONNECT는 **실행 중 외부 네트워크를 전혀 사용하지 않습니다**(외부 AI API·CDN·폰트·텔레메트리 없음, OCR 모델 자동 다운로드 없음).
외부 연결이 필요한 것은 최초 준비물(Python 패키지·OCR 모델)뿐입니다.

## 1. 인터넷 PC에서 준비 (대상 PC와 같은 OS·Python 버전)
```bat
py -3.12 -m pip download -r requirements.txt -d wheels
py -3.12 scripts\fetch_models.py
```
- 반입물: 소스 ZIP, `wheels\` 폴더, `models\ocr\korean_PP-OCRv5_rec_mobile.onnx`
- OCR 모델 SHA-256: `cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b`
  (출처: RapidOCR v3.10.0 배포본, PaddleOCR PP-OCRv5 한국어 인식 모델, Apache-2.0. 문자 검출 모델은 rapidocr 패키지에 포함)
- 기관 절차에 따라 악성코드 검사·SBOM·라이선스 검토 후 반입

## 2. 폐쇄망 PC에서 설치
```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --no-index --find-links wheels -r requirements.txt
.venv\Scripts\python.exe scripts\fetch_models.py --from D:\반입\korean_PP-OCRv5_rec_mobile.onnx
start-demo.cmd --no-install
```
`fetch_models.py --from`은 SHA-256이 일치할 때만 설치합니다. `--check`로 설치 여부를 확인할 수 있습니다.

## 3. 검증 상태
- 런타임 오프라인 동작: 모델·패키지가 준비된 상태에서 외부 연결 없이 테스트 전체 실행(CDN·외부 요청 없음, CSP `default-src 'self'`로 브라우저 측 외부 요청 차단)
- `pip download` → `--no-index` 설치 절차 자체: **NOT TESTED**(개발 PC는 인터넷망)
