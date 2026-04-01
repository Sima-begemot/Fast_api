from typing import Annotated, Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
import redis.asyncio as aioredis
import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.app.core.security import decode_token
from src.app.db.mongo import get_users_repo
from src.app.db.repositories import UsersRepository
from jwt.exceptions import DecodeError, ExpiredSignatureError, InvalidTokenError
bearer_scheme = HTTPBearer(auto_error=False)

from src.app.core.config import settings
from src.app.core.logging import request_id_var
from src.app.db.repositories import TasksRepository, UsersRepository, MotorTasksRepository, MotorUsersRepository
from src.app.cache.redis import RedisCache
from src.app.external.nager import NagerImporter
from src.app.external.weather_open_meteo import WeatherImporter
from src.app.external.news_spaceflight import NewsImporter

# Глобальные пулы соединений (инициализируются при старте)
_mongo_client: AsyncIOMotorClient | None = None
_redis_pool: aioredis.ConnectionPool | None = None


async def init_dependencies():
    """Инициализация пулов соединений при старте приложения."""
    global _mongo_client, _redis_pool

    # MongoDB
    _mongo_client = AsyncIOMotorClient(
        settings.MONGO_DSN,
        maxPoolSize=settings.MONGO_POOL_SIZE
    )
    db = _mongo_client[settings.MONGO_DB]
    await db["users"].create_index("email", unique=True)
    await db["tasks"].create_index([("user_id", 1), ("date", 1)])
    await db["tasks"].create_index([("user_id", 1), ("type", 1)])
    await db["tasks"].create_index([("user_id", 1), ("meta.source_id", 1)], unique=True, sparse=True)

    # Индексы для пользователей
    await db["users"].create_index("email", unique=True)

    # Redis
    _redis_pool = aioredis.ConnectionPool.from_url(
        settings.REDIS_URL,
        max_connections=settings.REDIS_POOL_SIZE
    )


async def close_dependencies():
    """Закрытие пулов соединений при завершении приложения."""
    global _mongo_client, _redis_pool

    if _mongo_client:
        _mongo_client.close()

    if _redis_pool:
        await _redis_pool.aclose()



async def get_current_user(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(bearer_scheme)],
    users: Annotated[UsersRepository, Depends(get_users_repo)],
):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = credentials.credentials

    try:
        payload = decode_token(token)
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except DecodeError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {e}"
        )

    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id = payload["sub"]
    user = await users.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    return user


async def get_mongo_client() -> AsyncIOMotorClient:
    """Возвращает клиент MongoDB из пула."""
    if _mongo_client is None:
        raise RuntimeError("MongoDB client not initialized")
    return _mongo_client


async def get_mongo_db(
        client: Annotated[AsyncIOMotorClient, Depends(get_mongo_client)]
) -> AsyncIOMotorDatabase:
    """Возвращает базу данных MongoDB."""
    return client[settings.MONGO_DB]


async def get_redis_client() -> aioredis.Redis:
    """Возвращает клиент Redis из пула."""
    if _redis_pool is None:
        raise RuntimeError("Redis pool not initialized")
    return aioredis.Redis(connection_pool=_redis_pool)


async def get_http_client() -> httpx.AsyncClient:
    """Создает HTTP-клиент с настройками и request_id."""
    request_id = request_id_var.get("system")

    headers = {"Accept": "application/json"}
    if request_id:
        headers["X-Request-ID"] = request_id

    return httpx.AsyncClient(
        timeout=settings.HTTP_TIMEOUT,
        limits=httpx.Limits(
            max_connections=settings.HTTP_MAX_CONNECTIONS,
            max_keepalive_connections=5
        ),
        headers=headers
    )


async def get_tasks_repo(
        db: Annotated[AsyncIOMotorDatabase, Depends(get_mongo_db)]
) -> TasksRepository:
    """Возвращает репозиторий задач."""
    return MotorTasksRepository(db["tasks"])


async def get_users_repo(
        db: Annotated[AsyncIOMotorDatabase, Depends(get_mongo_db)]
) -> UsersRepository:
    """Возвращает репозиторий пользователей."""
    return MotorUsersRepository(db["users"])


async def get_cache_service(
        redis: Annotated[aioredis.Redis, Depends(get_redis_client)]
) -> RedisCache:
    """Возвращает сервис кеша."""
    return RedisCache(redis)

async def get_nager_importer(
    http_client: Annotated[httpx.AsyncClient, Depends(get_http_client)]
) -> NagerImporter:
    return NagerImporter(http_client)


async def get_weather_importer(
    http_client: Annotated[httpx.AsyncClient, Depends(get_http_client)]
) -> WeatherImporter:
    return WeatherImporter(http_client)


async def get_news_importer(
    http_client: Annotated[httpx.AsyncClient, Depends(get_http_client)]
) -> NewsImporter:
    return NewsImporter(http_client)


async def get_import_service(
    nager: Annotated[NagerImporter, Depends(get_nager_importer)],
    weather: Annotated[WeatherImporter, Depends(get_weather_importer)],
    news: Annotated[NewsImporter, Depends(get_news_importer)],
):
    async def execute_import():
        return {
            "nager": await nager.fetch_raw(),
            "weather": await weather.fetch_raw(),
            "news": await news.fetch_raw(),
        }
    return execute_import
