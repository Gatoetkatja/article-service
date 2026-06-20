"""
Apply schema milik Orang 2 (Article Service) ke DB untuk keperluan
testing mandiri WordCloud Service.

PENTING: Ini HANYA untuk testing lokal. Saat integrasi sesungguhnya,
schema dibuat oleh init.sql milik Orang 2, bukan oleh script ini.

Jalankan dari root wordcloud-service:
    python scripts/apply_schema.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_conn, release_conn

# Schema ini SAMA PERSIS dengan init.sql milik Orang 2
SCHEMA_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'article_status') THEN
        CREATE TYPE article_status AS ENUM (
            'SUBMITTED',
            'PROCESSING',
            'FORWARDED',
            'COMPLETED',
            'FAILED'
        );
    END IF;
END$$;

CREATE TABLE IF NOT EXISTS articles (
    id SERIAL PRIMARY KEY,
    sender_id INT NOT NULL,
    receiver_id INT NOT NULL,
    content TEXT NOT NULL,
    stemming_result TEXT DEFAULT NULL,
    wordcloud_path TEXT DEFAULT NULL,
    status article_status DEFAULT 'SUBMITTED',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_articles_updated_at ON articles;
CREATE TRIGGER update_articles_updated_at
    BEFORE UPDATE ON articles
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
"""


def apply_schema():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
        conn.commit()
        print("[Schema] Tabel articles + ENUM article_status + trigger berhasil dibuat")
        print("[Schema] Sekarang jalankan: python scripts/seed_article.py")
    finally:
        release_conn(conn)


if __name__ == "__main__":
    apply_schema()