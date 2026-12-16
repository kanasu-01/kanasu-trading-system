"""Optional progress callback for a single server-owned historical execution."""

from contextvars import ContextVar

observer = ContextVar("research_progress", default=None)


class Cancelled(Exception):
    """An explicit stop was observed at a safe historical computation boundary."""


def progress(stage, **counts):
    callback = observer.get()
    if callback:
        callback(stage, **counts)
