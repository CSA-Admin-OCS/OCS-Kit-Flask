"""One place for "now" in the Business backends: UTC, without a time zone attached (how the database stores it)."""
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)
