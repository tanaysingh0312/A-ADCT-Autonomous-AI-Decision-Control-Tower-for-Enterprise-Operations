"""
A-ADCT Redis Client
Used for caching state vectors, anomaly states, and inter-service data sharing.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger("aadct.redis")


class RedisCache:
    """Async Redis cache for shared state across services."""

    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self.redis_url = redis_url
        self._redis = None

    async def connect(self) -> None:
        try:
            import redis.asyncio as aioredis
            self._redis = aioredis.from_url(
                self.redis_url, decode_responses=True
            )
            await asyncio.wait_for(self._redis.ping(), timeout=1.5)
            logger.info(f"Redis cache connected: {self.redis_url}")
        except Exception as e:
            logger.warning(f"Redis unavailable, using in-memory fallback: {e}")
            self._redis = None
            self._fallback: Dict[str, str] = {}

    async def disconnect(self) -> None:
        if self._redis:
            await self._redis.close()

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        serialized = json.dumps(value, default=str)
        if self._redis:
            await self._redis.setex(key, ttl, serialized)
        else:
            self._fallback[key] = serialized

    async def get(self, key: str) -> Optional[Any]:
        if self._redis:
            data = await self._redis.get(key)
        else:
            data = getattr(self, '_fallback', {}).get(key)

        if data:
            return json.loads(data)
        return None

    async def delete(self, key: str) -> None:
        if self._redis:
            await self._redis.delete(key)
        else:
            self._fallback.pop(key, None)

    async def set_hash(self, key: str, mapping: Dict[str, Any], ttl: int = 300) -> None:
        serialized = {k: json.dumps(v, default=str) for k, v in mapping.items()}
        if self._redis:
            await self._redis.hset(key, mapping=serialized)
            await self._redis.expire(key, ttl)
        else:
            self._fallback[key] = json.dumps(serialized)

    async def get_hash(self, key: str) -> Optional[Dict[str, Any]]:
        if self._redis:
            data = await self._redis.hgetall(key)
            if data:
                return {k: json.loads(v) for k, v in data.items()}
        else:
            raw = self._fallback.get(key)
            if raw:
                data = json.loads(raw)
                return {k: json.loads(v) for k, v in data.items()}
        return None

    async def increment(self, key: str, amount: int = 1) -> int:
        if self._redis:
            return await self._redis.incrby(key, amount)
        else:
            current = int(self._fallback.get(key, 0))
            current += amount
            self._fallback[key] = str(current)
            return current

    async def get_counter(self, key: str) -> int:
        if self._redis:
            val = await self._redis.get(key)
            return int(val) if val else 0
        return int(self._fallback.get(key, 0))

    async def list_push(self, key: str, value: Any, max_len: int = 1000) -> None:
        serialized = json.dumps(value, default=str)
        if self._redis:
            await self._redis.lpush(key, serialized)
            await self._redis.ltrim(key, 0, max_len - 1)
        else:
            if key not in self._fallback:
                self._fallback[key] = "[]"
            lst = json.loads(self._fallback[key])
            lst.insert(0, value)
            self._fallback[key] = json.dumps(lst[:max_len], default=str)

    async def list_range(self, key: str, start: int = 0, end: int = -1) -> list:
        if self._redis:
            items = await self._redis.lrange(key, start, end)
            return [json.loads(i) for i in items]
        else:
            raw = self._fallback.get(key, "[]")
            lst = json.loads(raw)
            if end == -1:
                return lst[start:]
            return lst[start:end + 1]
