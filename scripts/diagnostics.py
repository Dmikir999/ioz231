"""Diagnostics do not authorize schedule changes."""
from datetime import datetime

def freshness(stamp,now):
    try:
        age=(now-datetime.fromisoformat(stamp)).total_seconds()
    except (TypeError,ValueError,OverflowError):
        return 'unknown'
    if age<0:return 'unknown'
    if age>=3600:return 'critical'
    if age>=1800:return 'warning'
    return 'fresh'

def diagnostics(payload,now):
    return {
        'excel_freshness':freshness(payload.get('excel_checked_at'),now),
        'vk_freshness':freshness(payload.get('vk_checked_at'),now),
        'excel_live':payload.get('source_live') is True,
        'vk_verified':payload.get('vk_ok') is True,
        'review_count':sum(r.get('status') in ('review','error') for r in payload['change_registry']) if 'change_registry' in payload else len(payload.get('notices',[])),
        'applied_count':len(set(payload.get('applied_change_links',[]))),
        'warning_count':len(payload.get('warnings',[])),
        'error_count':len(payload.get('errors',[])),
    }
