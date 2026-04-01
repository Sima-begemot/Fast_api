import hashlib
import json
from typing import Optional

import redis.asyncio as aioredis

from src.app.core.config import settings

import logging
logger = logging.getLogger(__name__)


class RedisCache:
    """Клиент для работы с Redis."""

    def __init__(self, client: aioredis.Redis):
        self.client = client

    async def connect(self):
        if self.client is not None:
            return

        self.client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    async def disconnect(self):
        if self.client:
            await self.client.close()
            self.client = None

    def _make_key(self, user_id: str, method: str, path: str, query_params: dict) -> str:
        """Формирует ключ кеша."""
        # Сортируем query-параметры для стабильности
        sorted_params = sorted(query_params.items())
        query_str = "&".join(f"{k}={v}" for k, v in sorted_params)
        query_hash = hashlib.sha256(query_str.encode()).hexdigest()[:16]

        return f"cache:{settings.APP_ENV}:{user_id}:{method}:{path}:{query_hash}"

    async def get(self, key: str) -> Optional[dict]:
        """Получает значение из кеша."""
        if not self.client:
            return None
        raw = await self.client.get(key)
        if raw:
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        return None

    async def set(self, key: str, value: dict, ttl: int, user_id: str, resource: str = "tasks"):
        """Сохраняет значение в кеш с TTL."""
        if not self.client:
            return
        try:
            data = json.dumps(value)
        except Exception as e:
            logger.error(f"Cache serialization failed: {e}")
            return

        size = len(data.encode("utf-8"))
        if size > settings.CACHE_MAX_BYTES:
            logger.warning(
                f"Skip cache write: size {size} > limit {settings.CACHE_MAX_BYTES} bytes"
            )
            return

        try:
            await self.client.set(key, data, ex=ttl)
        except Exception as e:
            logger.error(f"Cache write failed for key '{key}': {e}")
            return

        index_key = f"cache_index:{settings.APP_ENV}:{user_id}:{resource}"

        try:
            async with self.client.pipeline() as pipe:
                pipe.sadd(index_key, key)
                pipe.expire(index_key, ttl)
                await pipe.execute()
        except Exception as e:
            logger.error(f"Cache index update failed: {e}")

    async def invalidate_user_cache(self, user_id : str, resource: str = "tasks"):
        """
            Удаляет все кеш-ключи пользователя по ресурсу.
            """
        if not self.client:
            return
        index_key = f"cache_index:{settings.APP_ENV}:{user_id}:{resource}"

        try:
            keys = await self.client.smembers(index_key)
            if not keys:
                return
            async with self.client.pipeline() as pipe:
                for key in keys:
                    pipe.delete(key)
                pipe.delete(index_key)
                await pipe.execute()

        except Exception as e:
            logger.error(f"Failed to invalidate user cache: {e}")

