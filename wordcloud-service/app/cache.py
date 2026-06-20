import os
import json
import redis
from dotenv import load_dotenv

load_dotenv(override=True)

CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", 3600))   # default 1 jam
CACHE_PREFIX = "wc:result:"                              # wc:result:{article_id}

_client: redis.Redis | None = None


def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis(
            host=os.getenv("REDIS_HOST", "localhost"),
            port=int(os.getenv("REDIS_PORT", 6379)),
            db=int(os.getenv("REDIS_DB", 0)),
            decode_responses=True,
        )
    return _client


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def get_cached_result(article_id: int) -> dict | None:
    """
    Return dict {"article_id": ..., "image_path": ...} kalau cache hit.
    Return None kalau miss atau Redis tidak tersedia.
    """
    try:
        raw = get_client().get(f"{CACHE_PREFIX}{article_id}")
        if raw:
            print(f"[Cache] HIT article_id={article_id}")
            return json.loads(raw)
        print(f"[Cache] MISS article_id={article_id}")
        return None
    except redis.RedisError as e:
        # Jangan matikan service kalau Redis down
        print(f"[Cache] Redis error (get): {e}")
        return None


def set_cached_result(article_id: int, image_path: str):
    """Simpan hasil ke cache dengan TTL."""
    try:
        payload = json.dumps({"article_id": article_id, "image_path": image_path})
        get_client().setex(f"{CACHE_PREFIX}{article_id}", CACHE_TTL, payload)
        print(f"[Cache] SET article_id={article_id} ttl={CACHE_TTL}s")
    except redis.RedisError as e:
        print(f"[Cache] Redis error (set): {e}")


def delete_cached_result(article_id: int):
    """Invalidate cache untuk artikel tertentu."""
    try:
        get_client().delete(f"{CACHE_PREFIX}{article_id}")
    except redis.RedisError as e:
        print(f"[Cache] Redis error (delete): {e}")


def ping() -> bool:
    """Health check ke Redis."""
    try:
        return get_client().ping()
    except redis.RedisError:
        return False