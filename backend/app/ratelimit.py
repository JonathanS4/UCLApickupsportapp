# Slows down password guessing and email spam by counting recent attempts.
#
# Counts live in this server's memory, so they reset when the server restarts and aren't shared
# between several server copies. That's fine for one small server; if you ever run more than one,
# move the counts into Redis.

import os
import time
from collections import deque

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self):
        # key -> (window in seconds, times of recent attempts)
        self.attempts: dict[str, tuple[int, deque]] = {}

    def _recent(self, key: str, window: int, now: float) -> deque:
        _, times = self.attempts.setdefault(key, (window, deque()))
        while times and now - times[0] >= window:
            times.popleft()
        return times

    # Raises 429 if `key` already has `limit` attempts inside the last `window` seconds
    def check(self, key: str, limit: int, window: int) -> None:
        now = time.monotonic()
        times = self._recent(key, window, now)
        if len(times) >= limit:
            wait = int(window - (now - times[0])) + 1
            when = f"{wait} seconds" if wait < 90 else f"{-(-wait // 60)} minutes"
            raise HTTPException(status_code=429, detail=f"Too many attempts. Try again in {when}",
                                headers={"Retry-After": str(wait)})

    def record(self, key: str, window: int) -> None:
        now = time.monotonic()
        self._recent(key, window, now).append(now)
        if len(self.attempts) > 20000:
            self._sweep(now)

    # check, then count this attempt
    def hit(self, key: str, limit: int, window: int) -> None:
        self.check(key, limit, window)
        self.record(key, window)

    # Forget keys with nothing recent, so memory doesn't grow forever
    def _sweep(self, now: float) -> None:
        for key in list(self.attempts):
            window, times = self.attempts[key]
            if not times or now - times[-1] >= window:
                del self.attempts[key]

    def forget(self, key: str) -> None:
        self.attempts.pop(key, None)

    def clear(self) -> None:
        self.attempts.clear()


limiter = RateLimiter()


# Who is calling? Normally the address the connection came from. Behind a host's load balancer
# (Render, Fly, ...) that address is the load balancer's, so every user would look like one person.
# Setting TRUSTED_PROXY_HOPS=1 there makes us use the address the load balancer reports instead.
# Leave it unset anywhere else: the header can be faked by anyone talking to the server directly.
def clientip(request: Request) -> str:
    try:
        hops = int(os.getenv("TRUSTED_PROXY_HOPS") or 0)
    except ValueError:
        hops = 0
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if hops > 0 and len(forwarded) >= hops:
        return forwarded[-hops]
    return request.client.host if request.client else "unknown"
