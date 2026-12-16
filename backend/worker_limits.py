"""Settings scoped to the current local media worker."""

from contextvars import ContextVar

import psutil

threads = ContextVar("media_threads", default=2)


def available_mb():
    return psutil.virtual_memory().available // 2**20
