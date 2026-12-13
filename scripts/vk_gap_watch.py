"""Read-only comparison of fresh VK originals and the public schedule snapshot."""
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen

from scripts.group_context import GROUP_SPECS, group_pattern
from scripts.vk_source import fetch_vk_posts, post_url

PUBLIC_ROOT = 'https://dmikir999.github.io/ioz231/'
SNAPSHOTS = {g: PUBLIC_ROOT + ('schedule.json' if g == 'ИОЗ-231' else f"schedules/{v['slug']}.json")
             for g, v in GROUP_SPECS.items()}
GROUP = re.compile(r'(?<!\w)и\s*[оo0]\s*[з3][\s_‐‑–—−-]*231(?!\w)', re.I)
CHANGE = re.compile(r'\b(?:перен[её]с\w*|перенос\w*|отмен\w*|вместо|замен\w*|не\s+(?:будет|состоит\w*)|измен\w*|пройд[её]т|пройдут|состои\w*|назначен\w*|убран\w*|добавлен\w*|уточнен\w*|уточнён\w*|ауд(?:итори\w*)?|освобожд\w*)\b', re.I)
GRACE = timedelta(minutes=45)


def compare(posts, published, now, group='ИОЗ-231'):
    if group not in SNAPSHOTS or published.get('group') != group:
        raise ValueError('Неверная группа в опубликованном расписании')
    pattern = GROUP if group == 'ИОЗ-231' else group_pattern(group)
    checked = published.get('vk_checked_at')
    checked = datetime.fromisoformat(checked) if checked else None
    if checked is not None and (checked.tzinfo is None or checked > now):
        raise ValueError('Некорректное время проверки ВК')
    registry = {row['post_id']: row for row in published['change_registry']}
    rows = []
    for post in posts:
        text = unicodedata.normalize('NFKC', post.get('text',''))
        text = ''.join(c for c in text if unicodedata.category(c) != 'Cf')
        if not pattern.search(text) or not CHANGE.search(text):
            continue
        posted = datetime.fromtimestamp(max(post['date'], post.get('edited') or 0), timezone.utc)
        if now - posted < GRACE:
            continue
        known = registry.get(post['id'])
        current = known and (known.get('edited_at') or 0) >= (post.get('edited') or 0)
        if not checked or checked < posted or published.get('vk_ok') is not True:
            status = 'source_not_verified'
        elif not current:
            status = 'not_seen'
        elif known['status'] not in ('applied','confirmed'):
            status = known['status']
        else:
            continue
        rows.append(dict(group=group, post_id=post['id'], url=post_url(post), status=status,
                         edited_at=post.get('edited') or 0,
                         has_reason=bool(current and known.get('reason')),
                         has_attachments=bool(post.get('attachments') or post.get('copy_history'))))
    return sorted(rows, key=lambda row: row['post_id'])


def main():
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=2)
    raw = fetch_vk_posts(since=int(since.timestamp()))
    posts = [p for p in raw if not p.get('is_deleted') and
             max(p['date'], p.get('edited') or 0) >= since.timestamp()]
    discrepancies, unavailable = [], []
    for group, url in SNAPSHOTS.items():
        try:
            with urlopen(url, timeout=20) as response:
                published = json.load(response)
            discrepancies.extend(compare(posts, published, now, group))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            unavailable.append(group)
    print(json.dumps(dict(checked_at=now.isoformat(), source_posts=len(posts),
                          unavailable=unavailable, discrepancies=discrepancies), ensure_ascii=False))
    if unavailable:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
