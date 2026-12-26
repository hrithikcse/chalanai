"""Private workspaces, access code and upload rate limiting.

There are no user accounts. Each browser generates a random 256-bit workspace key and sends it as
`X-Workspace-Key`; every query is scoped to the SHA-256 of that key, so visitors never see each
other's invoices. Whoever holds the key owns the workspace, so treat it like a password.
"""
import hashlib
import hmac
import re
import threading
import time
from collections import deque
from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, Request

from .config import get_settings

WORKSPACE_KEY = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


def workspace_owner(x_workspace_key: Annotated[Optional[str], Header()] = None) -> str:
    if not x_workspace_key or not WORKSPACE_KEY.match(x_workspace_key):
        raise HTTPException(status_code=401, detail="Missing or invalid X-Workspace-Key header.")
    return hashlib.sha256(x_workspace_key.encode()).hexdigest()


Owner = Annotated[str, Depends(workspace_owner)]


def access_code_ok(code: Optional[str]) -> bool:
    settings = get_settings()
    if not settings.access_code_required:
        return True
    return hmac.compare_digest((code or "").strip().encode(), settings.access_code.strip().encode())


class RateLimiter:
    """In-memory sliding window. Per process, which is enough for a single-instance deployment."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, cost: int = 1) -> bool:
        now = time.monotonic()
        with self._lock:
            for stale in [k for k, h in self._hits.items() if not h or now - h[-1] > self.window]:
                del self._hits[stale]
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) + cost > limit:
                return False
            hits.extend([now] * cost)
            return True


upload_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
