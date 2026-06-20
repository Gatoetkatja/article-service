"""
Publish satu pesan test ke fanout exchange — mensimulasikan apa yang
dilakukan Article Service (Orang 2) saat artikel baru disubmit.

Jalankan dari root wordcloud-service:
    python scripts/publish_test.py <article_id>

Contoh:
    python scripts/publish_test.py 1
"""
import os
import sys
import json
from datetime import datetime, timezone
from urllib.parse import urlparse

import pika
from dotenv import load_dotenv

load_dotenv()

RABBITMQ_URL  = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE_NAME = os.getenv("RABBITMQ_EXCHANGE", "article_exchange")


def build_connection() -> pika.BlockingConnection:
    parsed = urlparse(RABBITMQ_URL)
    credentials = pika.PlainCredentials(
        username=parsed.username or "guest",
        password=parsed.password or "guest",
    )
    params = pika.ConnectionParameters(
        host=parsed.hostname or "localhost",
        port=parsed.port or 5672,
        virtual_host=parsed.path.lstrip("/") or "/",
        credentials=credentials,
    )
    return pika.BlockingConnection(params)


def publish(article_id: int):
    conn = build_connection()
    channel = conn.channel()

    # Declare exchange yang sama dengan consumer (idempotent, harus fanout)
    channel.exchange_declare(
        exchange=EXCHANGE_NAME, exchange_type="fanout", durable=True
    )

    payload = {
        "article_id": article_id,
        "sender_id": 1,
        "receiver_id": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    # routing_key dikosongkan karena fanout mengabaikan routing_key
    channel.basic_publish(
        exchange=EXCHANGE_NAME,
        routing_key="",
        body=json.dumps(payload),
        properties=pika.BasicProperties(
            delivery_mode=2,  # persistent message
            content_type="application/json",
        ),
    )

    print(f"[Publish] Pesan terkirim ke exchange '{EXCHANGE_NAME}':")
    print(f"          {json.dumps(payload, indent=2)}")
    conn.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/publish_test.py <article_id>")
        sys.exit(1)

    article_id = int(sys.argv[1])
    publish(article_id)