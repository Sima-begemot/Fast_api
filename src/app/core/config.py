from __future__ import annotations

from typing import Optional
import os
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()


@dataclass(frozen=True)
class Settings:
    MONGO_USER: str = os.getenv("MONGO_USER", "myuser")
    MONGO_PASSWORD: str = os.getenv("MONGO_PASSWORD", "mypassword")
    MONGO_HOST: str = os.getenv("MONGO_HOST", "localhost")
    MONGO_PORT: int = int(os.getenv("MONGO_PORT", 27018))
    MONGO_DB: str = os.getenv("MONGO_DB", "planner")
    MONGO_AUTH_DB: str = os.getenv("MONGO_AUTH_DB", "admin")

    @property
    def MONGO_DSN(self) -> str:
        """Полная строка подключения к MongoDB с аутентификацией."""
        return (
            f"mongodb://{self.MONGO_USER}:{self.MONGO_PASSWORD}"
            f"@{self.MONGO_HOST}:{self.MONGO_PORT}/{self.MONGO_DB}"
            f"?authSource={self.MONGO_AUTH_DB}"
        )

    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-secret-change-me-32-characters-minimum")
    JWT_ALG: str = os.getenv("JWT_ALG", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", 60))
    PROJECT_DIR: Path = Path(__file__).resolve().parents[2]
    TEMPLATES_DIR: Path = PROJECT_DIR / "src" / "app" / "templates"
    PROJECT_DIR: Path = Path(__file__).resolve().parents[2]
    HTTP_TIMEOUT: int = int(os.getenv("HTTP_TIMEOUT", "10"))
    HTTP_MAX_CONNECTIONS: int = int(os.getenv("HTTP_MAX_CONNECTIONS", "10"))

    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    APP_NAME: str = os.getenv("APP_NAME", "studplanner")
    APP_ENV: str = os.getenv("APP_ENV", "dev")
    CACHE_ENABLED: bool = os.getenv("CACHE_ENABLED", "true").lower() == "true"

    # TTL для кеша GET /tasks (в секундах)
    CACHE_TTL_TASKS_SECONDS: int = int(os.getenv("CACHE_TTL_TASKS_SECONDS", "900"))

    # Настройки логирования
    LOG_LEVEL : str = "INFO"
    LOG_FORMAT: str = "json"
    LOG_FILE_PATH: str = "logs/app.log"
    LOG_ROTATE_MB: int = 10
    LOG_BACKUP_COUNT: int = 5

    # Настройки кеширования
    CACHE_TTL_SECONDS: int = 900
    CACHE_MAX_BYTES: int = 1_048_576
    CACHE_TTL_TASKS: Optional[int] = None
    CACHE_TTL_PREVIEW: int = 300

    # Фоновые задачи
    SCHEDULER_ENABLED: bool = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"
    AUTO_IMPORT_ENABLED: bool = os.getenv("AUTO_IMPORT_ENABLED", "false").lower() == "true"
    AUTO_IMPORT_INTERVAL_MINUTES: int = int(os.getenv("AUTO_IMPORT_INTERVAL_MINUTES", "60"))
    CLEANUP_ENABLED: bool = os.getenv("CLEANUP_ENABLED", "true").lower() == "true"
    CLEANUP_INTERVAL_HOURS: int = int(os.getenv("CLEANUP_INTERVAL_HOURS", "24"))
    CLEANUP_EXPIRED_DAYS: int = int(os.getenv("CLEANUP_EXPIRED_DAYS", "90"))
    REMINDERS_ENABLED: bool = os.getenv("REMINDERS_ENABLED", "true").lower() == "true"
    REMINDER_CHECK_INTERVAL_MINUTES: int = int(os.getenv("REMINDER_CHECK_INTERVAL_MINUTES", "15"))
    REMINDER_BEFORE_MINUTES: int = int(os.getenv("REMINDER_BEFORE_MINUTES", "30"))

    # Пул соединений
    MONGO_POOL_SIZE: int = int(os.getenv("MONGO_POOL_SIZE", "10"))
    REDIS_POOL_SIZE: int = int(os.getenv("REDIS_POOL_SIZE", "10"))



    @property
    def access_token_timedelta(self) -> timedelta:
        return timedelta(minutes=self.JWT_EXPIRE_MINUTES)


settings = Settings()
