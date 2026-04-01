import logging
from datetime import datetime, timedelta

from src.app.core.config import settings
from src.app.core.deps import get_mongo_db, get_mongo_client
from src.app.db.repositories import TasksRepository, MotorTasksRepository, MotorUsersRepository

logger = logging.getLogger("scheduler")
logger.setLevel(logging.INFO)


async def auto_import_task():
    """Автоматический импорт данных из внешних API."""
    logger.info("Auto-import task started")
    imported_count = 0
    users_count = 0
    try:
        # Получаем зависимости
        client = await get_mongo_client()
        db = await get_mongo_db(client=client)
        tasks_repo = MotorTasksRepository(db["tasks"])
        users_repo = MotorUsersRepository(db["users"])

        # Получаем список активных пользователей
        # (можно добавить поле last_active или использовать всех)
        users = await users_repo.list_all()

        imported_count = 0
        for user in users:
            pass
    except Exception as e:
        logger.error(f"Auto-import failed: {e}", exc_info=True)
    finally:
        logger.info(
            f"Auto-import completed: imported {imported_count} tasks from {users_count} users"
        )


async def cleanup_expired_tasks():
    """Автоматическая очистка устаревших задач."""
    try:

        client = await get_mongo_client()
        db = await get_mongo_db(client=client)
        tasks_repo = MotorTasksRepository(db["tasks"])

        cutoff_date = datetime.now() - timedelta(days=settings.CLEANUP_EXPIRED_DAYS)

        # Удаляем завершенные задачи старше N дней
        deleted_completed = await tasks_repo.delete_many(
            status="completed",
            date_lt=cutoff_date
        )

        # Удаляем задачи с датой в прошлом (старше N дней)
        deleted_expired = await tasks_repo.delete_many(
            date_lt=cutoff_date
        )

        total_deleted = deleted_completed + deleted_expired
        logger.info(f"Cleanup completed: removed {total_deleted} expired tasks")
    except Exception as e:
        logger.error(f"Cleanup failed: {e}", exc_info=True)



async def check_reminders():
    """Проверка напоминаний о предстоящих событиях."""
    logger.info("Reminder check started")
    try:
        client = await get_mongo_client()
        db = await get_mongo_db(client=client)
        tasks_repo = MotorTasksRepository(db["tasks"])

        now = datetime.now()
        reminder_time = now + timedelta(minutes=settings.REMINDER_BEFORE_MINUTES)

        # Находим задачи с датой в ближайшие N минут
        upcoming_tasks = await tasks_repo.find_upcoming(
            date_from=now,
            date_to=reminder_time
        )
        count = 0
        for task in upcoming_tasks or []:
            logger.info(
                f"Reminder: '{task['title']}' in {settings.REMINDER_BEFORE_MINUTES} minutes",
                extra={"user_id": task["user_id"], "task_id": task["id"]}
            )
            count+=1

        logger.info(f"Reminder checked: {count} tasks found")
    except Exception as e:
        logger.error(f"Reminders check failed: {e}", exc_info=True)