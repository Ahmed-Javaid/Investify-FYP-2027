"""In-memory token-bucket rate limiting per client; standard library only.

One process, one bucket table: the deployment runs a single uvicorn worker, so
this is a complete limit there. Several workers or machines would each keep
their own table and need a shared store instead.
"""
from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import OrderedDict


class TokenBucketLimiter:
    """Allow ``burst`` requests at once, refilled at ``per_minute`` per client key.

    The table keeps at most ``max_keys`` clients and forgets the least
    recently seen one first, so many distinct addresses cannot grow memory
    without bound. A forgotten client starts again with a full bucket.
    """

    def __init__(self, per_minute: float, burst: int, *, max_keys: int = 10_000, clock=time.monotonic):
        if not (isinstance(per_minute, (int, float)) and math.isfinite(per_minute) and per_minute > 0):
            raise ValueError("per_minute must be a positive finite number")
        if type(burst) is not int or burst < 1:
            raise ValueError("burst must be a positive integer")
        if type(max_keys) is not int or max_keys < 1:
            raise ValueError("max_keys must be a positive integer")
        self.rate = per_minute / 60.0
        self.burst = float(burst)
        self.max_keys = max_keys
        self._clock = clock
        self._buckets: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _refill(self, key: str, now: float, *, create: bool) -> list[float] | None:
        bucket = self._buckets.get(key)
        if bucket is None:
            if not create:
                return None
            bucket = [self.burst, now]
            self._buckets[key] = bucket
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
            return bucket
        bucket[0] = min(self.burst, bucket[0] + max(0.0, now - bucket[1]) * self.rate)
        bucket[1] = now
        self._buckets.move_to_end(key)
        return bucket

    def acquire(self, key: str) -> float:
        """Take one token: 0.0 when allowed, else the seconds until one is available."""
        with self._lock:
            bucket = self._refill(key, self._clock(), create=True)
            if bucket[0] >= 1.0:
                bucket[0] -= 1.0
                return 0.0
            return (1.0 - bucket[0]) / self.rate

    def wait_time(self, key: str) -> float:
        """Seconds until this client has a token, without taking one or adding a client."""
        with self._lock:
            bucket = self._refill(key, self._clock(), create=False)
            if bucket is None or bucket[0] >= 1.0:
                return 0.0
            return (1.0 - bucket[0]) / self.rate

    def __len__(self) -> int:
        return len(self._buckets)


def retry_after_seconds(wait: float) -> int:
    """Whole seconds for a Retry-After header; never zero."""
    return max(1, math.ceil(wait))


def client_key(scope: dict, trust_proxy_headers: bool) -> str:
    """The rate-limit key for an ASGI request: one IPv4 address or one IPv6 /64.

    With ``trust_proxy_headers`` the right-most X-Forwarded-For entry is used:
    the address the nearest proxy (Caddy) saw. Caddy discards any forwarded
    header a client sends unless trusted proxies are configured, so only enable
    this when the service port is reachable from the proxy alone.
    """
    host = None
    if trust_proxy_headers:
        hops = [hop.strip() for name, value in scope.get("headers", ()) if name == b"x-forwarded-for"
                for hop in value.decode("latin-1").split(",") if hop.strip()]
        if hops:
            host = hops[-1]
    if host is None:
        client = scope.get("client")
        host = client[0] if client else "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host[:64]
    if address.version == 6:
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)
