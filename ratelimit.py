"""Simple in-memory rate limiting of failed attempts per client IP.

IP addresses are kept only in memory (never in the database or logs) and are
forgotten once their failures are older than the time window.
"""

import math
import threading
import time
from collections import deque

from flask import request


class RateLimitExceeded(Exception):
    """Raised when a client has too many recent failures."""

    def __init__(self, retry_after):
        super().__init__(retry_after)
        self.retry_after = retry_after  # whole seconds until the next try


def client_ip():
    """Return the client's IP address as seen by this server.

    X-Forwarded-For is deliberately ignored: this prototype runs without a
    proxy, so that header could be set by anyone to dodge the limit.
    """
    return request.remote_addr or "unknown"


class Attempt:
    """One reserved attempt. Call succeeded() if it was not a failure."""

    def __init__(self, limiter, key, timestamp):
        self._limiter = limiter
        self._key = key
        self._timestamp = timestamp

    def succeeded(self):
        """Remove the reservation, so this attempt is not counted as a failure."""
        self._limiter._forget(self._key, self._timestamp)


class SlidingWindowLimiter:
    """Allow at most max_failures failures per key within window_seconds.

    attempt() checks the limit and reserves a slot in one locked step.
    The slot counts as a failure unless succeeded() is called. Because the
    check and the reservation happen together, simultaneous requests can
    never get more than max_failures failed attempts through.
    """

    def __init__(self, max_failures, window_seconds, clock=time.monotonic):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._entries = {}  # key -> deque of timestamps, oldest first
        self._last_cleanup = clock()

    def attempt(self, key):
        """Reserve one attempt for key, or raise RateLimitExceeded."""
        with self._lock:
            now = self._clock()
            self._cleanup_if_due(now)
            timestamps = self._entries.setdefault(key, deque())
            self._drop_expired(timestamps, now)
            if len(timestamps) >= self.max_failures:
                wait = timestamps[0] + self.window_seconds - now
                raise RateLimitExceeded(max(1, math.ceil(wait)))
            timestamps.append(now)
            return Attempt(self, key, now)

    def tracked_keys(self):
        """Number of keys currently held in memory (used by tests)."""
        with self._lock:
            return len(self._entries)

    def _forget(self, key, timestamp):
        with self._lock:
            timestamps = self._entries.get(key)
            if timestamps is None:
                return
            try:
                timestamps.remove(timestamp)
            except ValueError:
                pass  # already expired and cleaned up
            if not timestamps:
                del self._entries[key]

    def _drop_expired(self, timestamps, now):
        while timestamps and timestamps[0] <= now - self.window_seconds:
            timestamps.popleft()

    def _cleanup_if_due(self, now):
        """Once per window, forget every key without recent failures."""
        if now - self._last_cleanup < self.window_seconds:
            return
        for key in list(self._entries):
            self._drop_expired(self._entries[key], now)
            if not self._entries[key]:
                del self._entries[key]
        self._last_cleanup = now
