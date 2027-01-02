"""Shared notebook timestamps and owner-facing errors."""
from datetime import UTC, datetime


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Reject(Exception):
    def __init__(self, status, reason):
        self.status = status
        self.reason = reason
        super().__init__(reason)
