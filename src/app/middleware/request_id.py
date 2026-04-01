import time
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from src.app.core.logging import request_id_var, user_id_var, method_var, path_var


class RequestTracingMiddleware(BaseHTTPMiddleware):
    """Middleware для трассировки запросов."""

    async def dispatch(self, request: Request, call_next):
        # Читаем или генерируем Request ID

        # Сохраняем в request.state для использования в маршрутах

        # Измеряем время обработки (до выполнения маршрута)

        # Обрабатываем запрос (вызываем следующий middleware или маршрут)

        # Вычисляем длительность в миллисекундах

        # Добавляем заголовки в ответ

        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        user_id = request.headers.get("X-User-ID", "system")

        request_id_var.set(request_id)
        user_id_var.set(user_id)
        method_var.set(request.method)
        path_var.set(request.url.path)

        request.state.request_id = request_id
        request.state.user_id = user_id
        request.state.method = request.method
        request.state.path = request.url.path

        start_time = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start_time) * 1000

        request.state.status = response.status_code
        request.state.duration_ms = duration_ms

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = str(duration_ms)
        return response