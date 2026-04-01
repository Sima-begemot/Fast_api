from typing import Protocol, Any, TypedDict, List, Dict
from datetime import datetime

class TaskMeta(TypedDict, total=False):
    source_id: str
    extra: Any

class TaskDict(TypedDict):
    title: str
    date: datetime
    type: str
    status: str
    source: str
    meta: TaskMeta

class ExternalImporter(Protocol):
    """
    Протокол для всех внешних импортеров.
    """

    async def fetch_raw(self, request_id: str = None, **kwargs) -> Dict[str, Any] | List[Dict[str, Any]]:
        """
        Выполняет HTTP-запрос к внешнему API и возвращает сырые данные.

        Raises:
            httpx.HTTPStatusError: при ошибках HTTP
            httpx.TimeoutException: при таймауте
        """
        ...

    def normalize(self, raw: Dict[str, Any] | List[Dict[str, Any]], **kwargs) -> List[TaskDict]:
        """
        Нормализует сырые данные API к формату TaskDict.

        Returns:
            Список словарей с полями: title, date, type, status, source, meta
        """
        ...