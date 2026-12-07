"""Normalize a fixed, server-selected boundary for paginated history reads."""
from datetime import datetime,timezone


def snapshot_before(value=None):
    value=value or datetime.now(timezone.utc)
    if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
