import time
import threading
from enum import Enum


class State(Enum):
    CLOSED   = "CLOSED"    # normal, semua request jalan
    OPEN     = "OPEN"      # terlalu banyak error, semua request ditolak
    HALF_OPEN = "HALF_OPEN" # percobaan recovery


class CircuitBreaker:
    """
    Circuit breaker sederhana dengan tiga state: CLOSED → OPEN → HALF_OPEN → CLOSED.

    Params:
        failure_threshold : berapa kali gagal sebelum OPEN  (default 5)
        recovery_timeout  : detik sebelum coba HALF_OPEN    (default 30)
        success_threshold : berapa kali sukses di HALF_OPEN sebelum CLOSED (default 2)
    """

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
        success_threshold: int = 2,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold

        self._state = State.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._opened_at: float | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def state(self) -> State:
        with self._lock:
            if self._state == State.OPEN and self._opened_at is not None:
                if time.time() - self._opened_at >= self.recovery_timeout:
                    print(f"[CB:{self.name}] OPEN → HALF_OPEN")
                    self._state = State.HALF_OPEN
                    self._success_count = 0
            return self._state

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def call(self, func, *args, **kwargs):
        """
        Jalankan func. Kalau circuit OPEN, langsung raise CircuitOpenError.
        Kalau func raise exception, catat sebagai failure.
        """
        current = self.state

        if current == State.OPEN:
            raise CircuitOpenError(f"Circuit '{self.name}' is OPEN — request rejected")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as exc:
            self._on_failure()
            raise exc

    def _on_success(self):
        with self._lock:
            if self._state == State.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.success_threshold:
                    print(f"[CB:{self.name}] HALF_OPEN → CLOSED (recovered)")
                    self._state = State.CLOSED
                    self._failure_count = 0
            elif self._state == State.CLOSED:
                self._failure_count = 0  # reset kalau berhasil

    def _on_failure(self):
        with self._lock:
            self._failure_count += 1
            print(f"[CB:{self.name}] failure #{self._failure_count}")
            if self._state == State.HALF_OPEN:
                print(f"[CB:{self.name}] HALF_OPEN → OPEN (still failing)")
                self._state = State.OPEN
                self._opened_at = time.time()
            elif self._failure_count >= self.failure_threshold:
                print(f"[CB:{self.name}] CLOSED → OPEN (threshold reached)")
                self._state = State.OPEN
                self._opened_at = time.time()

    def status(self) -> dict:
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
        }


class CircuitOpenError(Exception):
    pass