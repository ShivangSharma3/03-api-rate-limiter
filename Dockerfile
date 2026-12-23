FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY rate_limiter/ ./rate_limiter/
COPY frontend/ ./frontend/
COPY core/ ./core/
RUN useradd --create-home limiter
USER limiter
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "core.main:app", "--host", "0.0.0.0", "--no-proxy-headers"]
