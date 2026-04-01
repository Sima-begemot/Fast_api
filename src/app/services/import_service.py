from typing import Any
from src.app.external.base import ExternalImporter
from src.app.db.repositories import TasksRepository
from src.app.models.tasks import ImportResult, ImportTaskOut


async def execute_import(
        importer: ExternalImporter,
        user_id: str,
        tasks_repo: TasksRepository,
        fetch_kwargs: dict[str, Any],
        normalize_kwargs: dict[str, Any] = None
) -> ImportResult:
    """
    Универсальная функция импорта:
    1. Вызывает importer.fetch_raw(**fetch_kwargs)
    2. Вызывает importer.normalize(raw, **normalize_kwargs)
    3. Сохраняет через tasks_repo.insert_many_generic()
    4. Формирует ImportResult

    Raises:
        httpx.HTTPStatusError: при ошибках внешнего API
        httpx.TimeoutException: при таймауте
    """
    normalize_kwargs = normalize_kwargs or {}

    # Fetch
    raw_data = await importer.fetch_raw(**fetch_kwargs)

    # Normalize
    normalized = importer.normalize(raw_data, **normalize_kwargs)

    # Save
    inserted_count, inserted_docs = await tasks_repo.insert_many_generic(
        user_id=user_id,
        items=normalized
    )

    # Format result
    details = [
        ImportTaskOut(
            id=doc["id"],
            title=doc["title"],
            date=doc["date"],
            type=doc["type"],
            status=doc["status"],
            source=doc["source"]
        )
        for doc in inserted_docs
    ]

    return ImportResult(
        imported=inserted_count,
        skipped=len(normalized) - inserted_count,
        details=details,
        errors=[]
    )