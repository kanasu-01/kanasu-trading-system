import logging

from core.logging.events import configure_logging as configure_logging


class SafeAccessLog(logging.Filter):
    """Keep request diagnostics without recording user-controlled URLs."""

    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            _client, method, _target, version, status = record.args
            record.args = ("-", method, "[private]", version, status)
            return True
        return False


def secure_request_logging():
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SafeAccessLog) for f in access.filters):
        access.addFilter(SafeAccessLog())


def _exclude_provider_payloads(record):
    return record.module not in {
        "smartConnect",
        "smartWebSocketV2",
        "smartApiWebsocket",
    }


def secure_provider_logging():
    # SmartAPI 1.5.5 writes through logzero's shared logger, including its
    # independently configured file handlers. Filter before any handler runs.
    from logzero import logger

    logger.addFilter(_exclude_provider_payloads)
    # These third-party transports log request headers or raw provider
    # responses. Our adapters report fixed errors to the application instead.
    for name in ("SmartApi.smartConnect", "SmartApi.smartWebSocketV2", "websocket"):
        logging.getLogger(name).disabled = True
