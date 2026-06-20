import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.cache import ping as cache_ping
from app.worker import start_workers, get_worker_status
from app.consumer import _cb as generator_cb

STATIC_DIR = os.getenv("WORDCLOUD_OUTPUT_DIR", "/app/static/wordclouds")

# StaticFiles butuh direktori sudah ada saat mount() dipanggil,
# jadi makedirs harus di level module, bukan di dalam lifespan.
os.makedirs(STATIC_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ──────────────────────────────────────────────────────────
    init_db()
    start_workers()
    yield
    # ── Shutdown ─────────────────────────────────────────────────────────
    # Worker thread adalah daemon → mati otomatis saat main process mati.
    print("[Main] Shutting down wordcloud-service")


app = FastAPI(
    title="WordCloud Service",
    description="Consume article events dari RabbitMQ, generate PNG word cloud, simpan ke DB.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static/wordclouds", StaticFiles(directory=STATIC_DIR, html=False), name="wordclouds")


# ---------------------------------------------------------------------------
# GET /health  — wajib ada sesuai aturan tim
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    redis_ok    = cache_ping()
    cb_status   = generator_cb.status()
    workers     = get_worker_status()
    alive_count = sum(1 for w in workers if w["alive"])

    # Service dianggap "ok" selama minimal 1 worker hidup
    overall = "ok" if alive_count > 0 else "degraded"

    return {
        "service": "wordcloud-service",
        "status": overall,
        "redis": "up" if redis_ok else "down",
        "circuit_breaker": cb_status,
        "workers": {
            "total": len(workers),
            "alive": alive_count,
            "detail": workers,
        },
    }


# ---------------------------------------------------------------------------
# GET /info  — opsional, berguna buat debugging konfigurasi
# ---------------------------------------------------------------------------
@app.get("/info")
def info():
    return {
        "worker_count": int(os.getenv("WORKER_COUNT", 3)),
        "cache_ttl_seconds": int(os.getenv("CACHE_TTL_SECONDS", 3600)),
        "rabbitmq_queue": os.getenv("RABBITMQ_QUEUE", "wordcloud_queue"),
        "rabbitmq_exchange": os.getenv("RABBITMQ_EXCHANGE", "article_exchange"),
        "output_dir": STATIC_DIR,
    }