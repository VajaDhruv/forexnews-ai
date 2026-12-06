import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any


class RingBufferLogHandler(logging.Handler):
    """Stores recent log records in memory for the Data & Model Health module."""

    def __init__(self, maxlen: int = 200) -> None:
        super().__init__()
        self.records_buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.records_buffer.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": self.format(record),
                }
            )
        except Exception:
            pass


ring_log_handler = RingBufferLogHandler(maxlen=250)


def setup_logging(level: str = "INFO") -> None:
    log_level = getattr(logging, level.upper(), logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(log_level)
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)
    ring_log_handler.setFormatter(formatter)
    if ring_log_handler not in root.handlers:
        root.addHandler(ring_log_handler)


def get_recent_logs(limit: int = 50, level: str | None = None) -> list[dict[str, Any]]:
    logs = list(ring_log_handler.records_buffer)
    if level:
        logs = [r for r in logs if r["level"] == level.upper()]
    return list(reversed(logs[-limit:]))
