"""Simple limits per visitor, kept in memory."""
import time
from collections import deque

from fastapi import HTTPException, Request


class Limiter:
    def __init__(self, times: int, seconds: float, message: str):
        self.times, self.seconds, self.message = times, seconds, message
        self._seen: dict[str, deque] = {}

    def _recent(self, who: str) -> deque:
        now = time.monotonic()
        if len(self._seen) > 5000:          # forget visitors who are gone
            self._seen = {k: v for k, v in self._seen.items() if v and now - v[-1] < self.seconds}
        q = self._seen.setdefault(who, deque())
        while q and now - q[0] > self.seconds:
            q.popleft()
        return q

    def check(self, request: Request) -> None:
        if len(self._recent(visitor(request))) >= self.times:
            raise HTTPException(429, self.message)

    def add(self, request: Request) -> None:
        self._recent(visitor(request)).append(time.monotonic())

    def use(self, request: Request) -> None:
        self.check(request)
        self.add(request)

    def forget(self, request: Request) -> None:
        self._seen.pop(visitor(request), None)


def visitor(request: Request) -> str:
    """Behind a proxy every visitor seems to be the proxy. Cloudflare (which Render uses) puts the real address in
    CF-Connecting-IP and overwrites what visitors send; X-Forwarded-For can be faked, except for its last entry."""
    services = getattr(request.app.state, "services", None)
    if services and services.settings.current().behind_proxy:
        real = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[-1]
        if real.strip():
            return real.strip()[:64]
    return request.client.host if request.client else "?"
