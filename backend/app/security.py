"""Security for a single API worker behind a same-origin proxy."""

import math
import os
from collections import OrderedDict, deque
from hashlib import sha256
from threading import BoundedSemaphore, Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request

from .settings import DEFAULT_ORIGINS, settings

ALLOWED_ORIGINS = settings.allowed_origins
COOKIE_SECURE = settings.cookie_secure


def require_same_origin(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site")
    # A browser cannot send this custom header cross-origin without a CORS preflight.
    if (
        request.headers.get("x-velvet") != "1"
        or (origin is not None and origin not in ALLOWED_ORIGINS)
        or site == "cross-site"
    ):
        raise HTTPException(403, "Request origin rejected.")


class RateLimiter:
    """Bounded sliding windows for a single worker. No trust in raw forwarded headers."""

    def __init__(self) -> None:
        self._windows: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._lock = Lock()

    def check(self, action: str, key: str, maximum: int) -> None:
        with self._lock:
            now = monotonic()
            window = self._windows.setdefault((action, key), deque())
            self._windows.move_to_end((action, key))
            if len(self._windows) > 10_000:
                self._windows.popitem(last=False)
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= maximum:
                delay = math.ceil(window[0] + 60 - now)
                raise HTTPException(
                    429, "Too many attempts. Try again later.", headers={"Retry-After": str(delay)}
                )
            window.append(now)


def digest(value: str) -> str:
    """For high-entropy random session tokens and limiter keys only."""
    return sha256(value.encode("utf-8")).hexdigest()


limiter = RateLimiter()


def throttle(request: Request) -> None:
    limits = {"register": 10, "login": 30, "refresh": 60}
    action = request.url.path.rsplit("/", 1)[-1]
    if action in limits:
        host = request.client.host if request.client else "unknown"
        limiter.check(action, host, limits[action])


# Bound memory under concurrent sign-ins. Each hash uses 32 MiB.
_hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)
_slots = BoundedSemaphore(4)
_dummy_hash = _hasher.hash(os.urandom(32))


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    # Spend comparable work for a missing account and an incorrect password.
    with _slots:
        try:
            return _hasher.verify(stored or _dummy_hash, password) and bool(stored)
        except VerifyMismatchError:
            return False
        except (InvalidHashError, VerificationError):
            # A damaged stored hash must fail closed, not expose a DB error.
            # Do one comparable dummy verification for malformed hashes.
            try:
                _hasher.verify(_dummy_hash, password)
            except (InvalidHashError, VerificationError):
                pass
            return False
