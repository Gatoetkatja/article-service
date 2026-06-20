"""
Seed satu artikel test ke DB untuk keperluan testing manual.
Jalankan dari root wordcloud-service:
    python scripts/seed_article.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_conn, release_conn

SAMPLE_CONTENT = (
    "Kecerdasan buatan dan pembelajaran mesin mengubah cara industri teknologi "
    "bekerja. Data science menjadi keahlian penting di era digital. Banyak "
    "perusahaan mengadopsi machine learning untuk analisis data, otomasi proses, "
    "dan pengambilan keputusan. Python menjadi bahasa pemrograman paling populer "
    "untuk pengembangan model kecerdasan buatan dan pengolahan data berskala besar."
)


def seed():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO articles (sender_id, receiver_id, content, status)
                VALUES (%s, %s, %s, 'SUBMITTED')
                RETURNING id
                """,
                (1, 2, SAMPLE_CONTENT),
            )
            article_id = cur.fetchone()[0]
        conn.commit()
        print(f"[Seed] Artikel berhasil dibuat dengan id={article_id}")
        print(f"[Seed] Gunakan id ini untuk publish: python scripts/publish_test.py {article_id}")
        return article_id
    finally:
        release_conn(conn)


if __name__ == "__main__":
    seed()