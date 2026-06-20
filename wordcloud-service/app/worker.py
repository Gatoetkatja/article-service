import os
import time
import threading
from dotenv import load_dotenv

from app.consumer import start_consumer

load_dotenv(override=True)

WORKER_COUNT   = int(os.getenv("WORKER_COUNT", 3))
MONITOR_INTERVAL = int(os.getenv("WORKER_MONITOR_INTERVAL", 10))  # detik

# Registry thread yang sedang jalan — diakses oleh monitor dan health endpoint
_threads: list[threading.Thread] = []
_lock = threading.Lock()


def _spawn_worker(worker_id: int) -> threading.Thread:
    """Buat dan langsung start satu worker thread."""
    t = threading.Thread(
        target=start_consumer,
        args=(worker_id,),
        name=f"wc-worker-{worker_id}",
        daemon=True,
    )
    t.start()
    print(f"[Worker] Thread wc-worker-{worker_id} started")
    return t


def _monitor(worker_count: int):
    """
    Jalankan di background thread terpisah.
    Setiap MONITOR_INTERVAL detik, cek apakah ada worker thread yang mati.
    Kalau mati (is_alive() == False), spawn ulang dengan worker_id yang sama.
    """
    while True:
        time.sleep(MONITOR_INTERVAL)
        with _lock:
            for i, t in enumerate(_threads):
                if not t.is_alive():
                    print(f"[Worker] wc-worker-{i} mati, restart...")
                    new_t = _spawn_worker(i)
                    _threads[i] = new_t


def start_workers() -> list[threading.Thread]:
    """
    Spawn WORKER_COUNT consumer thread + 1 monitor thread.

    Kenapa thread bukan process?
    pika tidak thread-safe untuk satu connection, tapi aman kalau
    tiap thread punya connection sendiri — dan start_consumer() memang
    membuat connection baru per pemanggilan.
    """
    global _threads

    with _lock:
        for i in range(WORKER_COUNT):
            t = _spawn_worker(i)
            _threads.append(t)

    # Monitor thread — daemon juga, ikut mati kalau main process mati
    monitor_thread = threading.Thread(
        target=_monitor,
        args=(WORKER_COUNT,),
        name="wc-monitor",
        daemon=True,
    )
    monitor_thread.start()
    print(f"[Worker] {WORKER_COUNT} workers + 1 monitor running")

    return _threads


def get_worker_status() -> list[dict]:
    """Return status semua worker — dipanggil dari /health endpoint."""
    with _lock:
        return [
            {
                "id": i,
                "name": t.name,
                "alive": t.is_alive(),
            }
            for i, t in enumerate(_threads)
        ]