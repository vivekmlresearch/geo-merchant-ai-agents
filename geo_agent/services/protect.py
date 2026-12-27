"""Rate limiting, caching and retries. Uses Memorystore (Redis) when REDIS_URL is set."""
import asyncio
import json
import os
import random
import time
from collections import OrderedDict


class MemoryStore:
    """Per-instance fallback. Limits are NOT shared between instances."""

    def __init__(self, max_items: int = 10_000, clock=time.monotonic):
        self.data, self.max_items, self.clock = OrderedDict(), max_items, clock

    def _live(self, key):
        item = self.data.get(key)
        if item and item[1] <= self.clock():
            del self.data[key]
            return None
        return item

    def _put(self, key, value, expires):
        self.data[key] = (value, expires)
        self.data.move_to_end(key)
        while len(self.data) > self.max_items:
            self.data.popitem(last=False)

    async def get(self, key):
        item = self._live(key)
        return item[0] if item else None

    async def set(self, key, value, ttl):
        self._put(key, value, self.clock() + ttl)

    async def incr(self, key, ttl, amount=1):
        item = self._live(key)
        count = (item[0] if item else 0) + amount
        self._put(key, count, item[1] if item else self.clock() + ttl)
        return count


class RedisStore:
    def __init__(self, url: str):
        import redis.asyncio as redis

        self.client = redis.from_url(url, decode_responses=True, socket_timeout=1)

    async def get(self, key):
        raw = await self.client.get(key)
        return json.loads(raw) if raw else None

    async def set(self, key, value, ttl):
        await self.client.set(key, json.dumps(value), ex=ttl)

    async def incr(self, key, ttl, amount=1):
        async with self.client.pipeline(transaction=True) as pipe:
            pipe.set(key, 0, ex=ttl, nx=True)
            pipe.incrby(key, amount)
            return (await pipe.execute())[1]


def make_store():
    url = os.getenv("REDIS_URL", "")
    return RedisStore(url) if url else MemoryStore()


RETRYABLE = ("429", "500", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")


def is_retryable(error: Exception) -> bool:
    return any(code in str(error) for code in RETRYABLE)


async def with_retry(call, attempts: int = 3, base: float = 0.5, sleep=asyncio.sleep):
    """Exponential backoff with jitter for overload errors only."""
    for attempt in range(attempts):
        try:
            return await call()
        except Exception as error:
            if attempt == attempts - 1 or not is_retryable(error):
                raise
            await sleep(base * 2 ** attempt + random.random() * base)
