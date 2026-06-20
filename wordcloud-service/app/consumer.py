import os
import json
import time
import pika
from urllib.parse import urlparse
from dotenv import load_dotenv

from app.database import (
    fetch_article_content,
    save_wordcloud_result,
    update_article_status,
)
from app.generator import generate_wordcloud
from app.cache import get_cached_result, set_cached_result
from app.circuit_breaker import CircuitBreaker, CircuitOpenError

load_dotenv(override=True)

RABBITMQ_URL   = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE_NAME  = os.getenv("RABBITMQ_EXCHANGE", "article_exchange")
QUEUE_NAME     = os.getenv("RABBITMQ_QUEUE", "wordcloud_queue")
PREFETCH_COUNT = int(os.getenv("PREFETCH_COUNT", 1))

# Circuit breaker di-share antar semua worker thread
_cb = CircuitBreaker(
    name="wordcloud_generator",
    failure_threshold=5,
    recovery_timeout=30,
    success_threshold=2,
)


def _build_connection() -> pika.BlockingConnection:
    """
    Parse RABBITMQ_URL (amqp://user:pass@host:port/vhost)
    dan buat BlockingConnection.
    """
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
        heartbeat=600,
        blocked_connection_timeout=300,
    )
    return pika.BlockingConnection(params)


def _process_message(article_id: int):
    """
    Alur utama per pesan:
      1. Cek cache → kalau hit, skip (idempotent)
      2. Update status → PROCESSING
      3. Ambil content dari DB
      4. Generate PNG via circuit breaker
      5. Simpan wordcloud_path ke kolom articles.wordcloud_path → COMPLETED
      6. Set cache
    """
    # 1. Cache hit? skip
    cached = get_cached_result(article_id)
    if cached:
        print(f"[Consumer] Cache hit, skip article_id={article_id}")
        return

    # 2. Tandai sedang diproses
    update_article_status(article_id, "PROCESSING")

    # 3. Ambil content
    content = fetch_article_content(article_id)
    if not content:
        print(f"[Consumer] Article {article_id} tidak ditemukan di DB")
        update_article_status(article_id, "FAILED")
        return

    # 4. Generate PNG via circuit breaker
    try:
        image_path = _cb.call(generate_wordcloud, article_id, content)
    except CircuitOpenError as e:
        print(f"[Consumer] Circuit OPEN, skip article_id={article_id}: {e}")
        update_article_status(article_id, "FAILED")
        return
    except Exception as e:
        print(f"[Consumer] Generator error article_id={article_id}: {e}")
        update_article_status(article_id, "FAILED")
        return

    # 5. Simpan ke kolom wordcloud_path di tabel articles + set COMPLETED
    save_wordcloud_result(article_id, image_path)

    # 6. Cache
    set_cached_result(article_id, image_path)
    print(f"[Consumer] Done article_id={article_id} → {image_path}")


def _on_message(channel, method, properties, body):
    """
    Callback RabbitMQ. Pisahkan error parsing payload vs error processing.
    """
    delivery_tag = method.delivery_tag

    # Parse payload
    try:
        payload = json.loads(body)
        article_id = int(payload["article_id"])
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        print(f"[Consumer] Payload invalid, discarded: {e} | body={body}")
        channel.basic_nack(delivery_tag=delivery_tag, requeue=False)
        return

    # Proses
    print(f"[Consumer] Received article_id={article_id}")
    try:
        _process_message(article_id)
        channel.basic_ack(delivery_tag=delivery_tag)
    except Exception as e:
        print(f"[Consumer] Unexpected error article_id={article_id}: {e}")
        channel.basic_nack(delivery_tag=delivery_tag, requeue=False)


def start_consumer(worker_id: int = 0):
    """
    Blokir dan consume dari QUEUE_NAME.
    Reconnect otomatis dengan exponential backoff.
    """
    retry_delay = 5

    while True:
        conn = None
        try:
            print(f"[Consumer-{worker_id}] Connecting to {RABBITMQ_URL}...")
            conn = _build_connection()
            channel = conn.channel()

            channel.exchange_declare(
                exchange=EXCHANGE_NAME, exchange_type="fanout", durable=True
            )
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.queue_bind(queue=QUEUE_NAME, exchange=EXCHANGE_NAME)
            channel.basic_qos(prefetch_count=PREFETCH_COUNT)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=_on_message)

            print(f"[Consumer-{worker_id}] Ready, waiting for messages...")
            retry_delay = 5
            channel.start_consuming()

        except pika.exceptions.AMQPConnectionError as e:
            print(f"[Consumer-{worker_id}] Connection error: {e} — retry in {retry_delay}s")
            time.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 60)
        except KeyboardInterrupt:
            print(f"[Consumer-{worker_id}] Stopped")
            break
        finally:
            if conn and not conn.is_closed:
                try:
                    conn.close()
                except Exception:
                    pass