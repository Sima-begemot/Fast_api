from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request

from src.app.cache.service import invalidate_user_cache
from src.app.core.deps import get_current_user, get_cache_service
from src.app.core.logging import method_var, path_var
from src.app.db.mongo import get_tasks_repo
from src.app.db.repositories import TaskDict, TasksRepository
from src.app.services.nager import fetch_nager_public_holidays, normalize_nager_item
from src.app.external.nager import NagerImporter
from src.app.services.import_service import execute_import
from src.app.models.tasks import ImportResult, ImportTaskOut
from src.app.cache.redis import RedisCache

from src.app.external.weather_open_meteo import WeatherImporter
from src.app.models.tasks import WeatherImportRequest
from src.app.external.news_spaceflight import NewsImporter
from src.app.models.tasks import NewsImportRequest
import httpx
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


@router.post("/nager", response_model=ImportResult)
async def import_nager(
    country: Annotated[str, Query(min_length=2, max_length=2, description="ISO-2")],
    year: Annotated[int, Query(ge=1900, le=2100)],
    request : Request,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
    cache: RedisCache = Depends(get_cache_service),
    importer : NagerImporter = Depends(get_nager_importer)
):
    try:
        raw_data = await fetch_nager_public_holidays(year, country)
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Внешний API не ответил вовремя (тайм-аут)."
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=502,
            detail=f"Ошибка сети при обращении к Nager API: {e}"
        )
    except ValueError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Ошибка обработки данных Nager API: {e}. "
                   f"Проверьте формат ответа для country={country}, year={year}."
        )
    except RuntimeError as e:
        raise HTTPException(
            status_code=502,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Неизвестная ошибка при обращении к внешнему API: {e}"
        )
    if not raw_data:
        return ImportResult(imported=0, skipped=0, details=[], errors=[])

    items = [normalize_nager_item(item, country=country) for item in raw_data]

    inserted_count, inserted_items = await tasks.insert_many_generic(
        user_id=user["id"],
        items=items,
    )

    skipped_count = len(items) - inserted_count
    skipped_items = [
        item.get("meta", {}).get("source_id", str(item))
        for item in items
        if item not in inserted_items
    ]

    result = ImportResult(
        imported=inserted_count,
        skipped=skipped_count,
        details=[ImportTaskOut(**t) for t in inserted_items],
        errors=[f"Пропущенные записи (дубликаты): {skipped_items}"] if skipped_items else [],
    )
    await invalidate_user_cache(str(user["id"]), resource="tasks", cache = cache)
    api_logger.info(
        "Nager import completed",
        extra={
            "http_method": request.method,
            "http_path": str(request.url.path),
            "http_status": status.HTTP_201_CREATED,
            "user_id": str(user["id"]),
        }
    )

    return result

@router.post("/weather", response_model=ImportResult)
async def import_weather(
    request: Request,
    request_body: WeatherImportRequest,
    tasks: TasksRepository = Depends(get_tasks_repo),
    importer: WeatherImporter = Depends(get_weather_importer),
    user=Depends(get_current_user),
    cache: RedisCache = Depends(get_cache_service)
):
    request_id = request.state.request_id

    result = await execute_import(
        importer=importer,
        tasks_repo=tasks,
        user_id=str(user["id"]),
        fetch_kwargs={
            "lat": request_body.lat,
            "lon": request_body.lon,
            "days": request_body.days,
            "request_id": request_id,
        },
        normalize_kwargs={
            "lat": request_body.lat,
            "lon": request_body.lon,
            "hot_from": request_body.hot_from,
            "cold_to": request_body.cold_to,
        },
    )
    await invalidate_user_cache(str(user["id"]), resource="tasks", cache=cache)

    api_logger.info(
        "Weather import completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": 200,
            "user_id": str(user["id"]),
        }
    )

    return result

@router.post("/news", response_model=ImportResult)
async def import_news(
    request: Request,
    request_body: NewsImportRequest,
    tasks: TasksRepository = Depends(get_tasks_repo),
    importer: NewsImporter = Depends(get_news_importer),
    user=Depends(get_current_user),
    cache: RedisCache = Depends(get_cache_service),
):
    api_logger = logging.getLogger("api")

    result = await execute_import(
        importer=importer,
        tasks_repo=tasks,
        user_id=str(user["id"]),
        fetch_kwargs=request_body.dict(),
        normalize_kwargs=request_body.dict(),
    )

    await invalidate_user_cache(str(user["id"]), resource="tasks", cache=cache)

    api_logger.info(
        "News import completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": 200,
            "user_id": str(user["id"]),
        }
    )

    return result

