import hashlib
from typing import Dict, Any
from urllib.parse import quote_plus

from src.app.core.config import settings


def make_cache_key(
    user_id: str,
    method: str,
    path: str,
    query_params: Dict[str, Any],
) -> str:
    sorted_items = sorted(query_params.items(), key=lambda x: x[0])

    query_string = "&".join(
        f"{quote_plus(str(k))}={quote_plus(str(v))}"
        for k, v in sorted_items
    )

    sha = hashlib.sha256(query_string.encode("utf-8")).hexdigest()[:16]

    return f"cache:{settings.APP_ENV}:{user_id}:{method}:{path}:{sha}"


def make_cache_index_key(
    user_id: str,
    resource: str = "tasks",
) -> str:
    return f"cache_index:{settings.APP_ENV}:{user_id}:{resource}"
