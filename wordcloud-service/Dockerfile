# ── Stage: runtime ───────────────────────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# System deps:
#   fonts-dejavu-core → wordcloud butuh font untuk render teks ke PNG
#   libpq-dev         → psycopg2-binary butuh ini di beberapa distro
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       fonts-dejavu-core \
       libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# ── Install Python deps dulu (layer ini di-cache selama requirements.txt tidak berubah)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Copy source code
COPY . .

# ── Buat direktori output dan pastikan permission benar
RUN mkdir -p /app/static/wordclouds

# ── Non-root user untuk keamanan
RUN useradd -m -u 1001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Healthcheck bawaan Docker — cocok dengan endpoint /health kita
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]