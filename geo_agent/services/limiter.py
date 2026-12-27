"""Token-bucket rate limiting: gateway -> Redis (Memorystore), one atomic script per check.

A bucket holds `capacity` tokens and refills at `rate` per second, so short bursts pass while the
long-run rate is capped. Costly work takes more tokens.
"""
import logging
import math
import time

log = logging.getLogger("geo")

LUA = """
local capacity, rate, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local state = redis.call('HMGET', KEYS[1], 'tokens', 'at')
local tokens = tonumber(state[1]) or capacity
local at = tonumber(state[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - at) * rate)
local allowed = 0
if tokens >= cost then tokens = tokens - cost; allowed = 1 end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'at', now)
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) + 1)
local wait = 0
if allowed == 0 then wait = math.ceil((cost - tokens) / rate) end
return {allowed, math.floor(tokens), wait}
"""


class Decision(tuple):
    """(allowed, remaining, retry_after_seconds)"""

    allowed = property(lambda self: self[0])
    remaining = property(lambda self: self[1])
    retry_after = property(lambda self: self[2])

    def __bool__(self):
        return self[0]


class LocalBuckets:
    """Per-instance buckets, used without Redis or while Redis is unreachable."""

    def __init__(self, clock=time.monotonic, max_keys: int = 10_000):
        self.clock, self.max_keys, self.state = clock, max_keys, {}

    def take(self, key, capacity, rate, cost) -> Decision:
        now = self.clock()
        tokens, at = self.state.pop(key, (capacity, now))
        tokens = min(capacity, tokens + max(0.0, now - at) * rate)
        allowed = tokens >= cost
        if allowed:
            tokens -= cost
        self.state[key] = (tokens, now)
        while len(self.state) > self.max_keys:
            del self.state[next(iter(self.state))]
        return Decision((allowed, math.floor(tokens), 0 if allowed else math.ceil((cost - tokens) / rate)))


_local = LocalBuckets()


async def take(store, key: str, per_minute: int, cost: int = 1, burst: int = None) -> Decision:
    capacity, rate = burst or per_minute, per_minute / 60
    cost = min(cost, capacity)
    client = getattr(store, "client", None)
    if client is not None:
        try:
            allowed, remaining, wait = await client.eval(LUA, 1, f"tb:{key}", capacity, rate, cost)
            return Decision((bool(allowed), int(remaining), int(wait)))
        except Exception:
            log.warning("Redis unavailable; limiting per instance", exc_info=True)
    buckets = getattr(store, "buckets", None)
    if buckets is None:
        buckets = _local if client is not None else LocalBuckets()
        if client is None:
            store.buckets = buckets
    return buckets.take(key, capacity, rate, cost)
