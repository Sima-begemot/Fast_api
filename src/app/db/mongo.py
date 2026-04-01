from __future__ import annotations

from typing import Optional

from fastapi import FastAPI
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from src.app.core.config import settings
from src.app.db.repositories import (
    MotorTasksRepository,
    MotorUsersRepository,
    TasksRepository,
    UsersRepository,
)

MONGO_CLIENT_KEY = "mongo_client"
MONGO_DB_KEY = "mongo_db"


def _get_db_from_app() -> AsyncIOMotorDatabase:
    from src.app.main import app  # локальный импорт, чтобы избежать цикла при старте
    db = getattr(app.state, MONGO_DB_KEY, None)
    if db is None:
        # Ленивая инициализация (на случай запуска без событий приложения — например, в некоторых средах)
        client = AsyncIOMotorClient(settings.MONGO_DSN)
        db = client[settings.MONGO_DB]
        app.state.__setattr__(MONGO_DB_KEY, db)
    return db


# Фабрики репозиториев (по умолчанию — Motor)
async def get_users_repo() -> UsersRepository:
    db = _get_db_from_app()
    return MotorUsersRepository(db["users"])


async def get_tasks_repo() -> TasksRepository:
    db = _get_db_from_app()
    return MotorTasksRepository(db["tasks"])
