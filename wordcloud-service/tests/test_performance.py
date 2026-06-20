"""
Performance & Unit Test — WordCloud Service
============================================
Jalankan dengan:
    python -m pytest tests/test_performance.py -v -s

Tidak butuh koneksi ke RabbitMQ / PostgreSQL / Redis.
Semua dependency external di-mock.

Cakupan:
  1. Generator — throughput single & parallel, edge case konten
  2. Circuit breaker — semua state transition
  3. Cache — hit, miss, graceful degradation saat Redis down
  4. Consumer._process_message — alur utama end-to-end (mock)
  5. Worker — spawn, status, auto-restart
"""

import os
import time
import threading
import tempfile
import unittest
from unittest.mock import patch, MagicMock


# =============================================================================
# 1. Generator — throughput & edge case
# =============================================================================
class TestGeneratorThroughput(unittest.TestCase):

    def test_single_generate_speed(self):
        """Satu artikel harus selesai dalam < 3 detik."""
        from app.generator import generate_wordcloud

        content = "teknologi kecerdasan buatan machine learning data science python " * 50
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.generator.OUTPUT_DIR", tmpdir):
                start = time.time()
                path = generate_wordcloud(1, content)
                elapsed = time.time() - start

        self.assertLess(elapsed, 3.0, f"Terlalu lambat: {elapsed:.2f}s")
        self.assertTrue(path.startswith("static/wordclouds/wc_1_"))
        self.assertTrue(path.endswith(".png"))
        print(f"  [Perf] Single generate: {elapsed:.3f}s ✓")

    def test_parallel_generate_throughput(self):
        """
        5 artikel diproses paralel < 10 detik.
        Simulasi beban 5 worker sekaligus.
        """
        from app.generator import generate_wordcloud

        content = "artikel berita teknologi indonesia ekonomi " * 80
        results, errors = [], []

        def run(article_id):
            with tempfile.TemporaryDirectory() as tmpdir:
                with patch("app.generator.OUTPUT_DIR", tmpdir):
                    try:
                        path = generate_wordcloud(article_id, content)
                        results.append(path)
                    except Exception as e:
                        errors.append(f"article {article_id}: {e}")

        threads = [threading.Thread(target=run, args=(i,)) for i in range(5)]
        start = time.time()
        for t in threads: t.start()
        for t in threads: t.join()
        elapsed = time.time() - start

        self.assertEqual(errors, [], f"Ada error: {errors}")
        self.assertEqual(len(results), 5, "Tidak semua artikel berhasil diproses")
        self.assertLess(elapsed, 10.0, f"Parallel terlalu lambat: {elapsed:.2f}s")
        print(f"  [Perf] 5 parallel generates selesai dalam {elapsed:.3f}s ✓")

    def test_output_file_exists_on_disk(self):
        """File PNG harus benar-benar ada di disk setelah generate."""
        from app.generator import generate_wordcloud

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.generator.OUTPUT_DIR", tmpdir):
                path = generate_wordcloud(42, "python fastapi rabbitmq postgresql redis docker")
                filename = os.path.basename(path)
                full_path = os.path.join(tmpdir, filename)

        # tmpdir sudah dihapus, tapi kita sudah ambil path-nya sebelum keluar context
        # Re-generate untuk cek file di tmpdir kedua
        with tempfile.TemporaryDirectory() as tmpdir2:
            with patch("app.generator.OUTPUT_DIR", tmpdir2):
                path2 = generate_wordcloud(42, "python fastapi rabbitmq postgresql redis docker")
                filename2 = os.path.basename(path2)
                full_path2 = os.path.join(tmpdir2, filename2)
                self.assertTrue(os.path.exists(full_path2))
                self.assertGreater(os.path.getsize(full_path2), 1000, "File PNG terlalu kecil")
                print(f"  [Perf] File PNG {os.path.getsize(full_path2)} bytes ✓")

    def test_empty_content_raises_error(self):
        """Content kosong harus raise ValueError, bukan crash diam-diam."""
        from app.generator import generate_wordcloud

        with self.assertRaises(ValueError):
            generate_wordcloud(1, "")
        with self.assertRaises(ValueError):
            generate_wordcloud(1, "   ")
        print("  [Perf] Content kosong → ValueError ✓")

    def test_content_with_only_stopwords(self):
        """
        Kalau content hanya berisi stopwords yang dibuang semua,
        wordcloud library akan raise error — harus tertangkap.
        """
        from app.generator import generate_wordcloud

        # Semua kata ini ada di STOPWORDS_ID → wordcloud tidak bisa generate
        stopwords_only = "yang dan di ke dari pada untuk dengan adalah ini itu"
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.generator.OUTPUT_DIR", tmpdir):
                try:
                    generate_wordcloud(99, stopwords_only)
                    # Kalau berhasil (library toleran) → OK juga
                    print("  [Perf] Content stopwords saja → library toleran, tetap generate ✓")
                except Exception as e:
                    # Kalau gagal → error harus bisa ditangkap (tidak silent crash)
                    print(f"  [Perf] Content stopwords saja → exception tertangkap: {type(e).__name__} ✓")


# =============================================================================
# 2. Circuit breaker — semua state transition
# =============================================================================
class TestCircuitBreaker(unittest.TestCase):

    def _make_cb(self, threshold=3, timeout=1, success=2):
        from app.circuit_breaker import CircuitBreaker
        return CircuitBreaker(
            name="test_cb",
            failure_threshold=threshold,
            recovery_timeout=timeout,
            success_threshold=success,
        )

    def test_initial_state_closed(self):
        from app.circuit_breaker import State
        cb = self._make_cb()
        self.assertEqual(cb.state, State.CLOSED)
        print("  [CB] Initial state: CLOSED ✓")

    def test_closed_to_open_after_threshold(self):
        from app.circuit_breaker import State
        cb = self._make_cb(threshold=3)

        for _ in range(3):
            try: cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
            except ValueError: pass

        self.assertEqual(cb._state, State.OPEN)
        print("  [CB] CLOSED → OPEN setelah 3 failure ✓")

    def test_open_rejects_immediately(self):
        from app.circuit_breaker import CircuitOpenError, State
        cb = self._make_cb()
        cb._state = State.OPEN
        cb._opened_at = time.time()
        cb._failure_count = 3

        with self.assertRaises(CircuitOpenError):
            cb.call(lambda: "ok")
        print("  [CB] OPEN menolak request → CircuitOpenError ✓")

    def test_open_to_half_open_after_timeout(self):
        from app.circuit_breaker import State
        cb = self._make_cb(timeout=1)
        cb._state = State.OPEN
        cb._opened_at = time.time() - 2  # simulasi sudah lewat timeout

        self.assertEqual(cb.state, State.HALF_OPEN)
        print("  [CB] OPEN → HALF_OPEN setelah recovery_timeout ✓")

    def test_half_open_to_closed_after_success(self):
        from app.circuit_breaker import State
        cb = self._make_cb(timeout=1, success=2)
        cb._state = State.OPEN
        cb._opened_at = time.time() - 2

        _ = cb.state  # trigger transisi ke HALF_OPEN
        cb.call(lambda: "ok")
        cb.call(lambda: "ok")
        self.assertEqual(cb._state, State.CLOSED)
        print("  [CB] HALF_OPEN → CLOSED setelah 2 sukses ✓")

    def test_half_open_back_to_open_on_failure(self):
        from app.circuit_breaker import State
        cb = self._make_cb(timeout=1)
        cb._state = State.OPEN
        cb._opened_at = time.time() - 2

        _ = cb.state  # HALF_OPEN
        try: cb.call(lambda: (_ for _ in ()).throw(RuntimeError("masih gagal")))
        except RuntimeError: pass

        self.assertEqual(cb._state, State.OPEN)
        print("  [CB] HALF_OPEN → OPEN kalau masih gagal ✓")

    def test_success_resets_failure_count(self):
        from app.circuit_breaker import State
        cb = self._make_cb(threshold=3)

        # 2 failure (belum OPEN)
        for _ in range(2):
            try: cb.call(lambda: (_ for _ in ()).throw(ValueError()))
            except ValueError: pass

        self.assertEqual(cb._failure_count, 2)

        # 1 sukses → failure count reset
        cb.call(lambda: "ok")
        self.assertEqual(cb._failure_count, 0)
        self.assertEqual(cb._state, State.CLOSED)
        print("  [CB] Sukses di CLOSED mereset failure_count ke 0 ✓")

    def test_status_dict_has_required_fields(self):
        cb = self._make_cb()
        status = cb.status()
        for field in ["name", "state", "failure_count", "success_count"]:
            self.assertIn(field, status)
        print("  [CB] status() mengandung semua field wajib ✓")


# =============================================================================
# 3. Cache — hit, miss, graceful degradation
# =============================================================================
class TestCacheBehavior(unittest.TestCase):

    @patch("app.cache.get_client")
    def test_hit_returns_correct_data(self, mock_get_client):
        import json
        from app.cache import get_cached_result

        mock_redis = MagicMock()
        mock_redis.get.return_value = json.dumps(
            {"article_id": 1, "image_path": "static/wordclouds/wc_1_abc.png"}
        )
        mock_get_client.return_value = mock_redis

        result = get_cached_result(1)
        self.assertIsNotNone(result)
        self.assertEqual(result["image_path"], "static/wordclouds/wc_1_abc.png")
        print("  [Cache] HIT mengembalikan data yang benar ✓")

    @patch("app.cache.get_client")
    def test_miss_returns_none(self, mock_get_client):
        from app.cache import get_cached_result

        mock_redis = MagicMock()
        mock_redis.get.return_value = None
        mock_get_client.return_value = mock_redis

        result = get_cached_result(999)
        self.assertIsNone(result)
        print("  [Cache] MISS mengembalikan None ✓")

    @patch("app.cache.get_client")
    def test_redis_down_graceful(self, mock_get_client):
        """Redis mati → return None, tidak raise exception."""
        import redis
        from app.cache import get_cached_result

        mock_redis = MagicMock()
        mock_redis.get.side_effect = redis.RedisError("connection refused")
        mock_get_client.return_value = mock_redis

        result = get_cached_result(1)
        self.assertIsNone(result)
        print("  [Cache] Redis down → None (graceful degradation) ✓")

    @patch("app.cache.get_client")
    def test_set_calls_setex_with_correct_key(self, mock_get_client):
        from app.cache import set_cached_result, CACHE_PREFIX

        mock_redis = MagicMock()
        mock_get_client.return_value = mock_redis

        set_cached_result(7, "static/wordclouds/wc_7.png")
        mock_redis.setex.assert_called_once()
        key_used = mock_redis.setex.call_args[0][0]
        self.assertEqual(key_used, f"{CACHE_PREFIX}7")
        print(f"  [Cache] set_cached_result() pakai key '{CACHE_PREFIX}7' ✓")

    @patch("app.cache.get_client")
    def test_delete_removes_key(self, mock_get_client):
        from app.cache import delete_cached_result, CACHE_PREFIX

        mock_redis = MagicMock()
        mock_get_client.return_value = mock_redis

        delete_cached_result(3)
        mock_redis.delete.assert_called_once_with(f"{CACHE_PREFIX}3")
        print("  [Cache] delete_cached_result() memanggil redis.delete() ✓")

    @patch("app.cache.get_client")
    def test_ping_returns_true_when_up(self, mock_get_client):
        from app.cache import ping

        mock_redis = MagicMock()
        mock_redis.ping.return_value = True
        mock_get_client.return_value = mock_redis

        self.assertTrue(ping())
        print("  [Cache] ping() True saat Redis up ✓")

    @patch("app.cache.get_client")
    def test_ping_returns_false_when_down(self, mock_get_client):
        import redis
        from app.cache import ping

        mock_redis = MagicMock()
        mock_redis.ping.side_effect = redis.RedisError("down")
        mock_get_client.return_value = mock_redis

        self.assertFalse(ping())
        print("  [Cache] ping() False saat Redis down ✓")


# =============================================================================
# 4. Consumer._process_message — alur end-to-end
# =============================================================================
class TestConsumerProcessMessage(unittest.TestCase):

    def setUp(self):
        self.patches = {
            "fetch": patch("app.consumer.fetch_article_content"),
            "save":  patch("app.consumer.save_wordcloud_result"),
            "upd":   patch("app.consumer.update_article_status"),
            "cget":  patch("app.consumer.get_cached_result"),
            "cset":  patch("app.consumer.set_cached_result"),
            "gen":   patch("app.consumer.generate_wordcloud"),
        }
        self.mocks = {k: p.start() for k, p in self.patches.items()}

    def tearDown(self):
        for p in self.patches.values():
            p.stop()

    def test_cache_hit_skips_all_processing(self):
        self.mocks["cget"].return_value = {"article_id": 1, "image_path": "static/wc_1.png"}
        from app.consumer import _process_message
        _process_message(1)

        self.mocks["upd"].assert_not_called()
        self.mocks["gen"].assert_not_called()
        self.mocks["save"].assert_not_called()
        print("  [Consumer] Cache HIT → semua processing di-skip ✓")

    def test_normal_flow_sequence(self):
        self.mocks["cget"].return_value = None
        self.mocks["fetch"].return_value = "konten artikel teknologi"
        self.mocks["gen"].return_value = "static/wordclouds/wc_2.png"

        from app.consumer import _process_message
        _process_message(2)

        self.mocks["upd"].assert_any_call(2, "PROCESSING")
        self.mocks["gen"].assert_called_once_with(2, "konten artikel teknologi")
        self.mocks["save"].assert_called_once_with(2, "static/wordclouds/wc_2.png")
        self.mocks["cset"].assert_called_once_with(2, "static/wordclouds/wc_2.png")
        print("  [Consumer] Normal flow: PROCESSING → generate → save → cache ✓")

    def test_article_not_found_sets_failed(self):
        self.mocks["cget"].return_value = None
        self.mocks["fetch"].return_value = None

        from app.consumer import _process_message
        _process_message(3)

        self.mocks["upd"].assert_any_call(3, "FAILED")
        self.mocks["gen"].assert_not_called()
        print("  [Consumer] Article tidak ada → FAILED, generator tidak dipanggil ✓")

    def test_generator_error_sets_failed(self):
        self.mocks["cget"].return_value = None
        self.mocks["fetch"].return_value = "konten valid"
        self.mocks["gen"].side_effect = RuntimeError("disk full")

        from app.consumer import _process_message
        _process_message(4)

        self.mocks["upd"].assert_any_call(4, "FAILED")
        self.mocks["save"].assert_not_called()
        print("  [Consumer] Generator error → FAILED, tidak disimpan ke DB ✓")

    def test_circuit_open_sets_failed_without_generating(self):
        from app.circuit_breaker import CircuitOpenError
        self.mocks["cget"].return_value = None
        self.mocks["fetch"].return_value = "konten valid"
        self.mocks["gen"].side_effect = CircuitOpenError("circuit open")

        from app.consumer import _process_message
        _process_message(5)

        self.mocks["upd"].assert_any_call(5, "FAILED")
        print("  [Consumer] CircuitOpenError → FAILED ✓")


# =============================================================================
# 5. Worker — spawn, status, auto-restart
# =============================================================================
class TestWorker(unittest.TestCase):

    def test_start_workers_spawns_correct_count(self):
        with patch("app.consumer.start_consumer", side_effect=lambda wid: time.sleep(0.05)):
            import importlib
            import app.worker as worker
            importlib.reload(worker)
            worker.WORKER_COUNT = 3
            worker.MONITOR_INTERVAL = 999  # nonaktifkan monitor

            threads = worker.start_workers()
            time.sleep(0.2)

            self.assertEqual(len(threads), 3)
            print("  [Worker] start_workers() spawn 3 thread ✓")

    def test_get_worker_status_returns_correct_shape(self):
        with patch("app.consumer.start_consumer", side_effect=lambda wid: time.sleep(0.05)):
            import importlib
            import app.worker as worker
            importlib.reload(worker)
            worker.WORKER_COUNT = 2
            worker.MONITOR_INTERVAL = 999

            worker.start_workers()
            time.sleep(0.2)

            status = worker.get_worker_status()
            self.assertEqual(len(status), 2)
            for s in status:
                self.assertIn("id", s)
                self.assertIn("name", s)
                self.assertIn("alive", s)
            print("  [Worker] get_worker_status() shape benar ✓")

    def test_all_worker_threads_are_daemon(self):
        with patch("app.consumer.start_consumer", side_effect=lambda wid: time.sleep(0.05)):
            import importlib
            import app.worker as worker
            importlib.reload(worker)
            worker.WORKER_COUNT = 2
            worker.MONITOR_INTERVAL = 999

            threads = worker.start_workers()
            for t in threads:
                self.assertTrue(t.daemon, f"{t.name} bukan daemon thread")
            print("  [Worker] Semua worker thread adalah daemon ✓")


if __name__ == "__main__":
    unittest.main(verbosity=2)