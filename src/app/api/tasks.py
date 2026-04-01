from __future__ import annotations

from datetime import date as date_cls, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, Response

from src.app.core.deps import get_current_user
from src.app.db.mongo import get_tasks_repo
from src.app.db.repositories import TaskDict, TasksRepository
from src.app.models.tasks import TaskCreate, TaskOut, TaskUpdate
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError
from src.app.cache.redis import RedisCache

from src.app.cache.service import get_cached_response, set_cached_response, invalidate_user_cache
from src.app.core.config import settings
import logging
from src.app.core.deps import (
    get_tasks_repo,
    get_nager_importer,
    get_weather_importer,
    get_news_importer,
    get_import_service,
    get_cache_service
)

router = APIRouter()
api_logger = logging.getLogger("api")


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    request : Request,
    payload: TaskCreate,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
    cache: RedisCache = Depends(get_cache_service)
):
    task_data: TaskDict = payload.dict()
    task_data["user_id"] = str(user['id'])
    task_data.setdefault("meta", {})
    task_data["meta"].setdefault("source_id", f"local_{task_data['date']}_{task_data['title']}")
    if "date" in task_data and isinstance(task_data["date"], date_cls):
        task_data["date"] = datetime.combine(task_data["date"], datetime.min.time())

    new_task = await tasks.create(user_id=str(user["id"]), data=task_data)
    await invalidate_user_cache(str(user["id"]), resource="tasks", cache=cache)
    api_logger.info(
        "Task created",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": status.HTTP_201_CREATED,
            "user_id": str(user["id"]),
        },
    )
    return TaskOut(**new_task)


@router.get("", response_model=list[TaskOut])
async def list_tasks(
        request: Request,
        response: Response,
        tasks: TasksRepository = Depends(get_tasks_repo),
        user=Depends(get_current_user),
        date: Optional[date_cls] = Query(default=None),
        type: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None),
        cache: RedisCache = Depends(get_cache_service)
):
    # Проверяем наличие Cache-Control: no-cache
    no_cache = request.headers.get("Cache-Control", "").lower() == "no-cache"
    # Формируем ключ кеша
    query_params = {
        "date": str(date) if date else "",
        "type": type or "",
        "q": q or "",
    }

    # Проверяем кеш
    cached_value = None
    is_hit = False
    if not no_cache:
        cached_value, is_hit = await get_cached_response(
            request=request,
            user_id=str(user["id"]),
            method=request.method,
            path=str(request.url.path),
            query_params=query_params,
            ttl=settings.CACHE_TTL_TASKS_SECONDS,
            force_refresh=False,
            cache=cache
        )
    if is_hit and cached_value:
        # Возвращаем кешированный ответ с заголовком
        response.headers["X-Cache"] = "HIT"
        return cached_value

    # Обрабатываем запрос
    user_tasks = await tasks.list(user["id"], date_eq=date, type_eq=type, q=q)
    if not user_tasks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tasks found",
        )

    await set_cached_response(
        user_id=str(user["id"]),
        method=request.method,
        path=str(request.url.path),
        query_params=query_params,
        value=user_tasks,
        ttl=settings.CACHE_TTL_TASKS_SECONDS,
        resource="tasks",
        cache=cache
    )
    response.headers["X-Cache"] = "MISS"
    return user_tasks


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, tasks: TasksRepository = Depends(get_tasks_repo), user=Depends(get_current_user)):
    task = await tasks.get(str(user["id"]), task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task['user_id'] != str(user['id']):
        raise HTTPException(status_code=403, detail="Access denied")
    return TaskOut(**task)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    request : Request,
    task_id: str,
    patch: TaskUpdate,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
    cache: RedisCache = Depends(get_cache_service)
):
    task = await tasks.get(str(user["id"]), task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")

    patch_data = patch.dict(exclude_unset=True)
    if not patch_data:
        raise HTTPException(status_code=400, detail="Нет данных для обновления")

    if "date" in patch_data and patch_data["date"] is None:
        raise HTTPException(status_code=400, detail="Поле 'date' не может быть None")

    try:
        updated_task = await tasks.update(str(user["id"]), task_id, patch_data)
    except PyMongoError as e:
        raise HTTPException(status_code=500, detail=f"Ошибка при обновлении задачи: {e}")

    if not updated_task:
        raise HTTPException(status_code=404, detail="Задача не найдена после обновления")

    if updated_task.get("date") is None:
        raise HTTPException(status_code=400, detail="Поле 'date' не может быть пустым")

    await invalidate_user_cache(str(user["id"]), resource="tasks", cache=cache)
    api_logger.info(
        "Task updated",
        extra={
            "method": request.method,
            "path": str(request.url.path),
            "status": status.HTTP_200_OK,
            "user_id": str(user["id"]),
        },
    )

    return TaskOut(**updated_task)

@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(request : Request, task_id: str, tasks: TasksRepository = Depends(get_tasks_repo), user=Depends(get_current_user), cache: RedisCache = Depends(get_cache_service)):
    deleted_count = await tasks.delete(str(user["id"]), task_id)
    if deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found or access denied")
    await invalidate_user_cache(str(user["id"]), resource="tasks", cache=cache)
    api_logger.info(
        "Task deleted",
        extra={
            "method": request.method,
            "path": str(request.url.path),
            "status": status.HTTP_204_NO_CONTENT,
            "user_id": str(user["id"]),
        },
    )
    return
