FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr libreoffice-writer clamav \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt
COPY backend ./backend
COPY alembic.ini .env.example ./
COPY fixtures ./fixtures
ENV PYTHONPATH=/app/backend
RUN useradd --create-home --uid 10001 appuser && mkdir -p /var/lib/document-intelligence/uploads && chown -R appuser:appuser /app /var/lib/document-intelligence
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
