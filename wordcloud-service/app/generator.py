import os
import uuid
from wordcloud import WordCloud
from dotenv import load_dotenv

load_dotenv(override=True)

OUTPUT_DIR = os.getenv("WORDCLOUD_OUTPUT_DIR", "/app/static/wordclouds")

# Kata-kata umum Bahasa Indonesia yang perlu dibuang
STOPWORDS_ID = {
    "yang", "dan", "di", "ke", "dari", "pada", "untuk", "dengan",
    "adalah", "ini", "itu", "atau", "juga", "dalam", "tidak", "akan",
    "ada", "telah", "oleh", "karena", "saya", "kami", "kita", "mereka",
    "nya", "pun", "lah", "kah", "saja", "sudah", "bisa", "lebih",
    "ia", "dia", "anda", "kamu", "aku",
}


def generate_wordcloud(article_id: int, content: str) -> str:
    """
    Generate word cloud PNG dari content, simpan ke OUTPUT_DIR.
    Return path relatif file PNG (disimpan ke DB oleh caller).
    Raise exception kalau gagal — akan ditangkap circuit breaker di consumer.
    """
    if not content or not content.strip():
        raise ValueError(f"Content artikel {article_id} kosong, tidak bisa generate wordcloud")

    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    except OSError as e:
        raise RuntimeError(f"Tidak bisa membuat OUTPUT_DIR '{OUTPUT_DIR}': {e}")

    filename = f"wc_{article_id}_{uuid.uuid4().hex[:8]}.png"
    output_path = os.path.join(OUTPUT_DIR, filename)

    wc = WordCloud(
        width=800,
        height=400,
        background_color="white",
        max_words=100,
        stopwords=STOPWORDS_ID,
        collocations=False,
        prefer_horizontal=0.9,
    )
    wc.generate(content)
    wc.to_file(output_path)

    # Verifikasi file benar-benar tersimpan
    if not os.path.exists(output_path):
        raise RuntimeError(f"File PNG tidak ditemukan setelah generate: {output_path}")

    relative_path = f"static/wordclouds/{filename}"
    print(f"[Generator] Saved: {relative_path}")
    return relative_path