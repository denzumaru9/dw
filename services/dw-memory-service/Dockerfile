FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && useradd --system --create-home --uid 10001 dwservice

COPY dw_memory_service ./dw_memory_service
COPY migrations ./migrations

USER 10001:10001
EXPOSE 8080

CMD ["uvicorn", "dw_memory_service.app:app", "--host", "0.0.0.0", "--port", "8080"]
