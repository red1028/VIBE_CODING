# W-CONNECT ENTERPRISE 이미지 (NOT TESTED: 개발 PC에 Docker 미설치)
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m appuser && mkdir -p /app/data && chown appuser /app/data
COPY app app
COPY static static
COPY scripts scripts
# OCR 모델은 빌드 전에 scripts/fetch_models.py 로 models/ocr 에 반입해 둔다(오프라인 빌드)
COPY models models
USER appuser
ENV DATA_DIR=/app/data APP_MODE=production
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD ["python", "scripts/healthcheck.py"]
# 컨테이너 내부는 0.0.0.0 바인딩(포트 전달용). 호스트 공개는 compose의 127.0.0.1 바인딩 + NGINX(TLS)로만.
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--proxy-headers","--forwarded-allow-ips","*"]
