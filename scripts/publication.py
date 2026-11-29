"""Publish meaningful changes promptly; coalesce only unchanged check timestamps."""
from datetime import datetime, timedelta

STAMP_KEYS = frozenset(('updated_at', 'checked_at', 'excel_checked_at',
                        'vk_checked_at', 'sources_checked_at'))
HEARTBEAT = timedelta(minutes=15)


def should_publish(old, candidate, now, *, force=False):
    if force or not isinstance(old, dict):
        return True
    meaningful = lambda doc: {k: v for k, v in doc.items() if k not in STAMP_KEYS}
    if meaningful(old) != meaningful(candidate):
        return True
    try:
        last = datetime.fromisoformat(old['checked_at'])
        age = now - last
    except (KeyError, TypeError, ValueError):
        return True
    return age < timedelta(0) or age >= HEARTBEAT
