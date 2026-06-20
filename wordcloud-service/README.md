# WordCloud Service

Microservice yang mengonsumsi event artikel dari RabbitMQ, menghasilkan word cloud PNG, dan menyimpan path-nya ke PostgreSQL. Bagian dari sistem **ArticleSwap** (tanggung jawab Orang 4).

---

## Tanggung Jawab

- Consume pesan `article_id` dari RabbitMQ fanout exchange
- Ambil konten artikel dari PostgreSQL
- Generate file PNG word cloud menggunakan library `wordcloud`
- Simpan path gambar ke kolom `articles.wordcloud_path` + set status `COMPLETED`
- Cache hasil ke Redis agar artikel yang sama tidak diproses ulang
- Tolak proses saat generator gagal berulang via Circuit Breaker
- Jalankan beberapa worker paralel dengan auto-restart jika ada yang mati

---

## Struktur Folder

```
wordcloud-service/
├── app/
│   ├── main.py             # FastAPI entry point + /health + /info
│   ├── consumer.py         # RabbitMQ consumer + logika processing
│   ├── generator.py        # Generate PNG word cloud
│   ├── database.py         # Koneksi PostgreSQL + query helper
│   ├── cache.py            # Redis caching layer
│   ├── circuit_breaker.py  # Circuit breaker (CLOSED/OPEN/HALF_OPEN)
│   └── worker.py           # Spawn & monitor parallel consumer thread
├── scripts/
│   ├── apply_schema.py     # Apply schema (HANYA untuk testing lokal)
│   ├── seed_article.py     # Seed artikel test ke DB
│   └── publish_test.py     # Publish pesan test ke exchange
├── tests/
│   └── test_performance.py # 28 unit & performance test
├── static/
│   └── wordclouds/         # Output PNG (saat dev lokal)
├── Dockerfile
├── .env.example
└── README.md
```

---

## Alur Pemrosesan

```
RabbitMQ (wordcloud_queue)
        │
        ▼
  consumer.py
  ┌─────────────────────────────────┐
  │ 1. Cek cache Redis              │
  │    └─ HIT  → selesai (skip)     │
  │    └─ MISS → lanjut             │
  │ 2. Update status → PROCESSING   │
  │ 3. Ambil content dari DB        │
  │    └─ NULL → status FAILED      │
  │ 4. generate_wordcloud()         │
  │    via Circuit Breaker          │
  │    └─ OPEN  → status FAILED     │
  │    └─ ERROR → status FAILED     │
  │ 5. Simpan wordcloud_path → DB   │
  │    status → COMPLETED           │
  │ 6. Simpan ke Redis cache        │
  │ 7. ACK pesan ke RabbitMQ        │
  └─────────────────────────────────┘
```

**Catatan idempotency:** cache di-key berdasarkan `article_id`, bukan isi konten.
Artikel yang sama tidak akan di-generate ulang selama masih ada di cache (TTL 1 jam).
Jika konten artikel berubah, panggil `delete_cached_result(article_id)` untuk
memaksa generate ulang.

---

## Menjalankan Secara Lokal (Windows / Development)

### Prasyarat

- Python 3.12+
- PostgreSQL (database `infrastruktur_db`)
- RabbitMQ
- Redis (opsional saat dev — service tetap jalan tanpa Redis)

### Setup

```powershell
cd wordcloud-service

# Virtual environment
python -m venv venv
.\venv\Scripts\activate

# Dependensi
pip install -r requirements.txt

# Salin env dan sesuaikan
copy .env.example .env
```

### Menjalankan RabbitMQ & Redis via Docker

```powershell
docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management
docker run -d --name redis -p 6379:6379 redis:7-alpine
```

Dashboard RabbitMQ: http://localhost:15672 (login `guest` / `guest`)

### Menjalankan Service

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Service siap saat muncul `[Consumer-N] Ready, waiting for messages...`

> **PENTING — perubahan `.env` butuh restart total.**
> Mengubah `.env` saja **tidak** memicu reload otomatis walaupun pakai `--reload`.
> WatchFiles hanya memantau file `.py`. Setelah mengubah `.env`, hentikan uvicorn
> (Ctrl+C) lalu jalankan ulang dari awal.

---

## Testing Manual End-to-End

```powershell
# 1. Buat tabel (HANYA untuk testing lokal — lihat catatan di bawah)
python scripts/apply_schema.py

# 2. Seed satu artikel — catat id yang dikembalikan
python scripts/seed_article.py

# 3. Publish pesan dengan id tersebut (misal id=2)
python scripts/publish_test.py 2
```

Log yang diharapkan di terminal uvicorn:

```
[Consumer] Received article_id=2
[Cache] MISS article_id=2
[Generator] Saved: static/wordclouds/wc_2_xxxxxxxx.png
[Cache] SET article_id=2 ttl=3600s
[Consumer] Done article_id=2 → static/wordclouds/wc_2_xxxxxxxx.png
```

Verifikasi:
- File PNG ada di folder `static/wordclouds/`
- Buka di browser: `http://localhost:8000/static/wordclouds/wc_2_xxxxxxxx.png`
- Cek DB: `SELECT id, status, wordcloud_path FROM articles WHERE id = 2;`
  → status `COMPLETED`, `wordcloud_path` terisi

**Uji idempotency** — publish ulang id yang sama → log akan menunjukkan
`Cache hit, skip` dan tidak generate PNG baru.

**Generate ulang** — hapus cache dulu:
```powershell
python -c "from app.cache import delete_cached_result; delete_cached_result(2)"
python scripts/publish_test.py 2
```

> **Catatan:** `apply_schema.py` hanya alat bantu testing mandiri. Membuat tabel
> `articles` adalah tanggung jawab Article Service (Orang 2) via `init.sql`.
> Script ini idempotent sehingga aman walaupun `init.sql` juga dijalankan.

---

## Path Output: Lokal vs Docker

Ini sumber kebingungan yang umum, baca dengan teliti:

| Environment | `WORDCLOUD_OUTPUT_DIR` | File PNG tersimpan di |
|-------------|------------------------|------------------------|
| **Dev lokal (Windows)** | `static/wordclouds` (relatif) | folder project |
| **Docker container** | `/app/static/wordclouds` (absolut) | dalam container |

- Untuk **dev lokal**, pakai path **relatif** (`static/wordclouds`) di `.env`.
  Path absolut `/app/...` di Windows akan diartikan sebagai `D:\app\...`
  (ikut root drive), bukan folder project.
- Untuk **Docker**, `Dockerfile` sudah benar pakai `/app/static/wordclouds`.
  **Jangan ubah Dockerfile.**
- Saat deploy via `docker-compose`, sebaiknya mount `static/wordclouds` sebagai
  volume agar PNG tetap ada walau container restart.

`.env` menang atas environment sistem karena service memakai
`load_dotenv(override=True)`.

---

## Environment Variables

| Variable | Default | Keterangan |
|----------|---------|------------|
| `DB_HOST` | `localhost` | Host PostgreSQL |
| `DB_PORT` | `5432` | Port PostgreSQL |
| `DB_NAME` | `infrastruktur_db` | Nama database (sesuai Orang 2) |
| `DB_USER` | `postgres` | User PostgreSQL |
| `DB_PASSWORD` | _(kosong)_ | Password PostgreSQL |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/` | URL koneksi RabbitMQ (sesuai Orang 2) |
| `RABBITMQ_EXCHANGE` | `article_exchange` | Nama fanout exchange |
| `RABBITMQ_QUEUE` | `wordcloud_queue` | Nama queue |
| `REDIS_HOST` | `localhost` | Host Redis |
| `REDIS_PORT` | `6379` | Port Redis |
| `REDIS_DB` | `0` | Nomor DB Redis |
| `CACHE_TTL_SECONDS` | `3600` | TTL cache (detik) |
| `WORKER_COUNT` | `3` | Jumlah consumer thread paralel |
| `PREFETCH_COUNT` | `1` | Pesan per worker sekaligus |
| `WORKER_MONITOR_INTERVAL` | `10` | Interval cek worker mati (detik) |
| `WORDCLOUD_OUTPUT_DIR` | `static/wordclouds` (lokal) / `/app/static/wordclouds` (Docker) | Direktori output PNG |

---

## Menjalankan dengan Docker

```bash
docker build -t wordcloud-service .
docker run --env-file .env -p 8000:8000 wordcloud-service
```

> Saat pakai Docker, set `WORDCLOUD_OUTPUT_DIR=/app/static/wordclouds` di env,
> dan `DB_HOST` / RabbitMQ host menunjuk ke nama service di compose
> (misal `amqp://rabbitmq:5672`), bukan `localhost`.

---

## API Endpoints

### `GET /health`

Health check wajib. Digunakan Docker `HEALTHCHECK` dan load balancer.

```json
{
  "service": "wordcloud-service",
  "status": "ok",
  "redis": "up",
  "circuit_breaker": {
    "name": "wordcloud_generator",
    "state": "CLOSED",
    "failure_count": 0,
    "success_count": 0
  },
  "workers": {
    "total": 3,
    "alive": 3,
    "detail": [
      { "id": 0, "name": "wc-worker-0", "alive": true },
      { "id": 1, "name": "wc-worker-1", "alive": true },
      { "id": 2, "name": "wc-worker-2", "alive": true }
    ]
  }
}
```

`status` bernilai `"degraded"` jika semua worker mati. `redis` bisa `"down"`
tanpa mematikan service (graceful degradation — proses tetap jalan tanpa cache).

### `GET /info`

Menampilkan konfigurasi aktif service.

### `GET /static/wordclouds/{filename}`

Mengakses file PNG hasil word cloud langsung via HTTP.

---

## Schema Database

### Tabel `articles` _(dibuat oleh Article Service / Orang 2)_

| Kolom | Tipe | Keterangan |
|-------|------|------------|
| `id` | SERIAL PK | ID artikel |
| `sender_id` | INT | ID pengirim |
| `receiver_id` | INT | ID penerima |
| `content` | TEXT | Isi artikel (sumber word cloud) |
| `stemming_result` | TEXT | Hasil stemming (milik Orang 3) |
| `wordcloud_path` | TEXT | **Path PNG — diisi oleh service ini** |
| `status` | `article_status` (ENUM) | `SUBMITTED` / `PROCESSING` / `FORWARDED` / `COMPLETED` / `FAILED` |
| `created_at` | TIMESTAMPTZ | Waktu dibuat |
| `updated_at` | TIMESTAMPTZ | Auto-update via trigger |

Service ini hanya **menulis** ke kolom `wordcloud_path` dan `status`.

---

## Menjalankan Test

```powershell
python -m pytest tests/test_performance.py -v -s
```

**28 test case**, tidak butuh koneksi ke RabbitMQ / PostgreSQL / Redis (semua di-mock).

Cakupan:
- Generator: throughput single & paralel, edge case konten kosong/stopwords
- Circuit breaker: semua 6 state transition
- Cache: hit, miss, graceful degradation saat Redis down
- Consumer: 5 skenario alur `_process_message`
- Worker: spawn, status shape, daemon thread

---

## Catatan Integrasi Tim

- **Orang 1 (DevOps):** tambahkan `wordcloud-service` + `redis` ke `docker-compose.yml`.
  Set `WORDCLOUD_OUTPUT_DIR=/app/static/wordclouds` dan mount sebagai volume.
  Host RabbitMQ/DB pakai nama service compose, bukan `localhost`.
- **Orang 2 (Article Service):** pastikan exchange `article_exchange` bertipe
  `fanout`, dan publish payload JSON berisi minimal `article_id`.
- **Orang 5 (Forwarding):** path PNG ada di `articles.wordcloud_path`,
  diakses via `GET /static/wordclouds/{filename}`.