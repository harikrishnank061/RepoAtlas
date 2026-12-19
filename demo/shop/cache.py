"""Time-to-live cache for product metadata."""
import time


class TTLCache:
    def __init__(self, ttl_seconds=60):
        self.ttl_seconds = ttl_seconds
        self.entries = {}

    def set(self, key, value):
        self.entries[key] = (value, time.monotonic() + self.ttl_seconds)

    def get(self, key):
        """Expired cache entries are removed lazily during reads."""
        entry = self.entries.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if time.monotonic() >= expires_at:
            del self.entries[key]
            return None
        return value
