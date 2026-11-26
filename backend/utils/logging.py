"""Structured logging with secret redaction."""
import logging
import re
import sys

_PATTERNS = [
    re.compile(r"(bot)\d{6,}:[A-Za-z0-9_-]{20,}"),          # Telegram bot token in URLs
    re.compile(r"(password|passwd|token|api[_-]?key|secret)(['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+", re.I),
    re.compile(r"(redis://:)[^@]+(@)"),
    re.compile(r"(mongodb://[^:]+:)[^@]+(@)"),
]


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        msg = _PATTERNS[0].sub(r"\1***", msg)
        msg = _PATTERNS[1].sub(r"\1\2***", msg)
        msg = _PATTERNS[2].sub(r"\1***\2", msg)
        msg = _PATTERNS[3].sub(r"\1***\2", msg)
        record.msg, record.args = msg, ()
        return True


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs full URLs (Telegram token!)
