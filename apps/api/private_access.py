"""Single-owner loopback capability, not a hospital identity system.

The launch code is shown only in the local terminal. A successful unlock replaces
the previous bearer token. The API serializes private requests and expiry so no
revoked token can start work between an authorization check and a mutation.
"""
import asyncio
import secrets
import time

IDLE_SECONDS = 15 * 60
ABSOLUTE_SECONDS = 8 * 60 * 60


class PrivateAccess:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.code = secrets.token_urlsafe(24)
        self.token = None
        self.started = self.touched = 0.0
        self.serial = asyncio.Lock()

    def expire(self, store):
        now = self.clock()
        if self.token and (now - self.touched >= IDLE_SECONDS or now - self.started >= ABSOLUTE_SECONDS):
            self.end(store)
            return True
        return False

    def authorize(self, header, *, touch=True):
        if not self.token or not header or len(header) != len(self.token) + 7 or not header.startswith("Bearer "):
            return False
        if not secrets.compare_digest(header[7:].encode(), self.token.encode()):
            return False
        if touch:
            self.touched = self.clock()
        return True

    def unlock(self, code):
        if not secrets.compare_digest(code.encode(), self.code.encode()):
            return None
        now = self.clock()
        # Reload/takeover does not extend the original absolute session lifetime.
        if not self.token:
            self.started = now
        self.touched = now
        self.token = secrets.token_urlsafe(32)
        return self.token

    def end(self, store):
        with store.lock:
            store._replace([], {})
        self.token = None
        self.started = self.touched = 0.0
