import os
import psycopg2
from psycopg2 import pool
from dotenv import load_dotenv

load_dotenv(override=True)

_pool: pool.ThreadedConnectionPool | None = None


def get_pool() -> pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = pool.ThreadedConnectionPool(
            minconn=2,
            maxconn=10,
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            dbname=os.getenv("DB_NAME", "infrastruktur_db"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", ""),
        )
    return _pool


def get_conn():
    return get_pool().getconn()


def release_conn(conn):
    get_pool().putconn(conn)


# ---------------------------------------------------------------------------
# init_db — TIDAK membuat tabel articles karena itu milik Orang 2.
# Kita hanya memastikan koneksi bisa dibuat.
# ---------------------------------------------------------------------------
def init_db():
    """Verifikasi koneksi ke DB berhasil saat startup."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        print("[DB] Koneksi berhasil ke infrastruktur_db")
    finally:
        release_conn(conn)


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------
def fetch_article_content(article_id: int) -> str | None:
    """Ambil content artikel. Return None kalau tidak ditemukan."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT content FROM articles WHERE id = %s",
                (article_id,)
            )
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        release_conn(conn)


def save_wordcloud_result(article_id: int, image_path: str):
    """
    Simpan path PNG ke kolom wordcloud_path di tabel articles milik Orang 2.
    Status di-set ke COMPLETED — trigger updated_at otomatis dari DB.
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE articles
                SET wordcloud_path = %s,
                    status = 'COMPLETED'
                WHERE id = %s
                """,
                (image_path, article_id),
            )
        conn.commit()
    finally:
        release_conn(conn)


def update_article_status(article_id: int, status: str):
    """
    Update status artikel. Nilai status harus sesuai ENUM article_status:
    SUBMITTED | PROCESSING | FORWARDED | COMPLETED | FAILED
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE articles SET status = %s WHERE id = %s",
                (status, article_id),
            )
        conn.commit()
    finally:
        release_conn(conn)