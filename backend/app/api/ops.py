"""In-memory TTL cache, per-IP rate limiter, and lightweight metrics tracker."""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass
class CacheEntry:
    key: str
    body_bytes: bytes
    etag: str
    expires_at: float


class TTLCache:
    """Thread-safe in-memory TTL cache with ETag support."""

    def __init__(self, ttl_seconds: int = 60) -> None:
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._entries: dict[str, CacheEntry] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> CacheEntry | None:
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.expires_at <= now:
                if entry is not None:
                    del self._entries[key]
                self.misses += 1
                return None
            self.hits += 1
            return entry

    def set(self, key: str, body_bytes: bytes) -> CacheEntry:
        etag = f'"{hashlib.sha256(body_bytes).hexdigest()[:24]}"'
        entry = CacheEntry(
            key=key,
            body_bytes=body_bytes,
            etag=etag,
            expires_at=time.monotonic() + self.ttl_seconds,
        )
        with self._lock:
            self._entries[key] = entry
        return entry

    def hit_rate(self) -> float:
        with self._lock:
            total = self.hits + self.misses
            return (self.hits / total) if total > 0 else 0.0


class RateLimiter:
    """Thread-safe sliding-window per-IP rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def allow(self, bucket_key: str, max_requests: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._events.setdefault(bucket_key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, math.ceil(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


class MetricsTracker:
    """Tracks request counts, p50/p95 latency, LLM wording share, and fallback count."""

    def __init__(self, max_samples: int = 2000) -> None:
        self._lock = threading.Lock()
        self.request_count = 0
        self.latencies_ms: deque[float] = deque(maxlen=max_samples)
        self.total_turns = 0
        self.llm_wording_turns = 0
        self.fallback_count = 0

    def record_request(self, latency_ms: float) -> None:
        with self._lock:
            self.request_count += 1
            self.latencies_ms.append(latency_ms)

    def record_turn(self, wording_source: str, used_fallback: bool) -> None:
        with self._lock:
            self.total_turns += 1
            if wording_source == "llm":
                self.llm_wording_turns += 1
            if used_fallback:
                self.fallback_count += 1

    def snapshot(self) -> dict[str, float | int]:
        with self._lock:
            lats = sorted(self.latencies_ms)
            if not lats:
                p50 = 0.0
                p95 = 0.0
            else:
                p50 = lats[min(len(lats) - 1, int(0.50 * (len(lats) - 1)))]
                p95 = lats[min(len(lats) - 1, int(0.95 * (len(lats) - 1)))]
            wording_share = (
                (self.llm_wording_turns / self.total_turns) if self.total_turns > 0 else 0.0
            )
            return {
                "request_count": self.request_count,
                "latency_p50_ms": round(p50, 2),
                "latency_p95_ms": round(p95, 2),
                "llm_wording_share": round(wording_share, 4),
                "fallback_count": self.fallback_count,
            }
