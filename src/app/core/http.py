import httpx
from src.app.core.config import settings
import logging

logger = logging.getLogger(__name__)

def create_http_client(request_id: str = None) -> httpx.AsyncClient:
    min_timeout = 1
    max_timeout = 60
    default_timeout = 10

    timeout_value = getattr(settings, "HTTP_TIMEOUT", default_timeout)
    if not isinstance(timeout_value, (int, float)) or timeout_value < min_timeout or timeout_value > max_timeout:
        logger.warning(f"Invalid HTTP_TIMEOUT={timeout_value}, using default={default_timeout}")
        timeout_value = default_timeout

    headers = {"Accept": "application/json"}

    if request_id:
        headers["X-Request-ID"] = request_id

    return httpx.AsyncClient(
        timeout=timeout_value,
        limits=httpx.Limits(
            max_connections=getattr(settings, "HTTP_MAX_CONNECTIONS", 10),
            max_keepalive_connections=5,
        ),
        headers=headers,
    )
