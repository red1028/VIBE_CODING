FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m appuser && mkdir /app/data && chown appuser /app/data
COPY app app
COPY static static
USER appuser
ENV DATA_DIR=/app/data
EXPOSE 8000
# 컨테이너 내부 바인딩은 0.0.0.0이어야 포트 전달이 됨. 호스트 공개는 compose.yaml의 '127.0.0.1:8000:8000'으로 127.0.0.1에만 제한.
# docker run 시에도 반드시 -p 127.0.0.1:8000:8000 형태로 실행할 것(-p 8000:8000 금지).
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
