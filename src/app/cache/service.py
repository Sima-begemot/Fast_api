from typing import Any, Callable, Optional, Dict
from functools import wraps

from fastapi import Request, Depends

from src.app.cache.keys import make_cache_key
from src.app.core.config import settings
from src.app.cache.redis import RedisCache



async def get_cached_response(
        request: Request,
        user_id : str,
        method : str,
        path : str,
        cache: RedisCache,
        query_params : Dict[str, Any],
        ttl: int,
        force_refresh: bool = False,
) -> tuple[Optional[dict], bool]:
    """
    Получает кешированный ответ.

    Returns:
        (cached_value, is_hit)
    """
    if not settings.CACHE_ENABLED or force_refresh:
        return None, False
    cache_key = make_cache_key(user_id=user_id, method=method, path=path, query_params=query_params)

    cashed_value=await cache.get(cache_key)
    if cashed_value is not None:
        return cashed_value, True

    return None, False



async def set_cached_response(cache: RedisCache, user_id : str, method : str, path : str, query_params : Dict[str, Any], value: dict, ttl: int, resource : str = "tasks"):
    """Сохраняет ответ в кеш."""
    cache_key = make_cache_key(user_id=user_id, method=method, path=path, query_params=query_params)
    await cache.set(cache_key, value, ttl, user_id=user_id, resource=resource)


async def invalidate_user_cache(user_id, cache: RedisCache, resource: str = "tasks"):
    """Удаляет все кеш-записи пользователя по ресурсу."""
    await cache.invalidate_user_cache(user_id, resource)