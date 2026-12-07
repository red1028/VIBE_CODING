# 오프라인 한국어·영어 OCR 모델

- 제공처: [Tesseract OCR tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast)
- 모델: `tessdata/kor.traineddata`, `tessdata/eng.traineddata`
- 원본: [한국어](https://github.com/tesseract-ocr/tessdata_fast/blob/main/kor.traineddata), [영어](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata)
- 라이선스: Apache License 2.0. 원문은 [LICENSE](LICENSE)에 포함되어 있습니다.
- 모델은 수정하지 않았으며 앱 실행 중 내려받거나 업데이트하지 않습니다.
- PyMuPDF가 포함한 Tesseract OCR 엔진에서 사용합니다. 모델과 이 디렉터리를 오프라인 배포 패키지에 함께 포함하세요.
- 한국어·영어 이외의 언어는 현재 앱의 기본 OCR 설정에 포함되지 않습니다.

원본 모델 파일의 SHA-256은 `SHA256SUMS`에 기록합니다. 다른 모델로 교체하면 출처·라이선스·해시와 OCR 회귀 테스트를 함께 갱신하세요.
