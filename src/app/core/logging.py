import logging
import json
import re
import queue
from logging.handlers import QueueHandler, QueueListener, RotatingFileHandler
from contextvars import ContextVar
from typing import Optional
from datetime import datetime, timezone

from src.app.core.config import settings

request_id_var: ContextVar[str] = ContextVar("request_id", default="system")
user_id_var: ContextVar[str] = ContextVar("user_id", default="anon")
method_var: ContextVar[str] = ContextVar("method", default="unknown")
path_var: ContextVar[str] = ContextVar("path", default="unknown")


class ContextCatchFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and isinstance(record.exc_info, tuple):
            exc_type, exc_value, exc_traceback = record.exc_info
            record.error = exc_type.__name__ if exc_type else None
            record.stack = logging.Formatter().formatException(record.exc_info)
        else:
            record.error = None
            record.stack = None
        return True


class SensitiveDataFilter(logging.Filter):
    SENSITIVE_PATTERNS = [
        re.compile(r"(?i)(password|passwd|pwd)[\s:=]+([^\s&]+)"),
        re.compile(r"(?i)(token)[\s:=]+([^\s&]+)"),
        re.compile(r"(?i)(api[_-]?key)[\s:=]+([^\s&]+)")
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        if not record.msg:
            return True
        try:
            message = str(record.getMessage())
            for pattern in self.SENSITIVE_PATTERNS:
                message = pattern.sub(lambda m: f"{m.group(1)}=******", message)
            record.msg = message
        except Exception:
            pass
        return True


class JSONFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    def format(self, record: logging.LogRecord) -> str:
        log = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", request_id_var.get()),
            "user_id": getattr(record, "user_id", user_id_var.get()),
            "method": getattr(record, "http_method", getattr(record, "method", method_var.get())),
            "path": getattr(record, "http_path", getattr(record, "path", path_var.get())),
            "status": getattr(record, "http_status", getattr(record, "status", None)),
            "duration_ms": getattr(record, "http_duration_ms", getattr(record, "duration_ms", None)),
        }

        if hasattr(record, "error") and record.error:
            log["error"] = record.error
        if hasattr(record, "stack") and record.stack:
            log["stack"] = record.stack

        return json.dumps(log, ensure_ascii=False)


listener: Optional[QueueListener] = None


def init_logging(settings):
    global listener

    log_queue = queue.Queue()
    queue_handler = QueueHandler(log_queue)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(settings.LOG_LEVEL)
    root.addHandler(queue_handler)

    stream_handler = logging.StreamHandler()
    file_handler = RotatingFileHandler(
        settings.LOG_FILE_PATH,
        maxBytes=settings.LOG_ROTATE_MB * 1024 * 1024,
        backupCount=settings.LOG_BACKUP_COUNT
    )

    formatter = JSONFormatter() if settings.LOG_FORMAT == "json" else logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    stream_handler.setFormatter(formatter)
    file_handler.setFormatter(formatter)

    context_filter = ContextCatchFilter()
    sensitive_filter = SensitiveDataFilter()

    for h in [stream_handler, file_handler, root]:
        h.addFilter(context_filter)
        h.addFilter(sensitive_filter)

    listener = QueueListener(log_queue, stream_handler, file_handler)
    listener.start()


def stop_logging():
    global listener
    if listener:
        listener.stop()


repository_logger = logging.getLogger("repository")
cache_logger = logging.getLogger("cache")
business_logger = logging.getLogger("business")
api_logger = logging.getLogger("api")
middleware_logger = logging.getLogger("middleware")