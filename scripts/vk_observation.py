"""First-check evidence. Capture the wall independently of the group filter."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import gzip
import json
import os


def public_original(post):
    """Keep public text, stable media references and captions, without API access keys."""
    item = {key: post[key] for key in ('owner_id', 'id', 'date', 'edited', 'text', 'is_deleted') if key in post}
    attachments = []
    for media in post.get('attachments', []):
        kind = media.get('type', '')
        content = media.get(kind, {})
        ref = {key: content[key] for key in ('owner_id', 'id', 'title', 'text', 'description', 'ext')
               if key in content and isinstance(content[key], (str, int))}
        attachments.append({'type': kind, **ref})
    item['attachments'] = attachments
    item['copy_history'] = [public_original(nested) for nested in post.get('copy_history', []) if isinstance(nested, dict)]
    return item


def write_observation(path, *, started, revision, previous, semester, excel, wall, timeline, result):
    raw = [public_original(p) for p in wall.originals
           if max(p.get('date', 0), p.get('edited', 0) or 0) >= started.timestamp() - 172800]
    # The inventory also records downtime. Full inputs are needed for checks near a post.
    recent = any(max(p.get('date', 0), p.get('edited', 0) or 0) >= started.timestamp() - 3600 for p in raw)
    record = dict(schema=1, started=started.isoformat(), revision=revision, originals=raw,
                  wall_checked=wall.checked, excel_live=excel.live, code_tree=os.getenv('VK_CODE_TREE', ''),
                  trigger=os.getenv('GITHUB_EVENT_NAME', 'local'), attempt=int(os.getenv('GITHUB_RUN_ATTEMPT', '1')))
    if recent and wall.checked and excel.live:
        record['inputs'] = dict(previous=asdict(previous), config=semester.config, switching=semester.switching,
                                excel=asdict(excel), wall=[public_original(p) for p in wall.originals],
                                looked_up=[public_original(p) for p in wall.looked_up], timeline=timeline)
        record['schedule'] = result
    with gzip.open(path, 'wt', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def replay(record):
    from datetime import date
    from dataclasses import fields
    from scripts.import_plan import ExcelCheck, PreviousSnapshots, Semester, WallCheck, verified_plan
    from scripts.vk_source import active_posts, sync_history, in_semester
    inputs = record['inputs']
    config = inputs['config']
    periods = [tuple(map(date.fromisoformat, interval)) for interval in config['periods']]
    semester = Semester(config, config['source'], periods, inputs['switching'])
    previous = PreviousSnapshots(**inputs['previous'])
    def lookup(ids):
        return [p for p in inputs['looked_up'] if p['id'] in ids]
    history, warnings = sync_history(previous.known_posts, inputs['wall'], lookup, periods,
                                     applied_links=previous.applied_links(semester.switching))
    ok = not any(p.get('state') == 'unavailable' and in_semester(p, periods) for p in history)
    wall = WallCheck(history, active_posts(history, periods), ok, True, None, warnings, [])
    excel = ExcelCheck(**{f.name: inputs['excel'][f.name] for f in fields(ExcelCheck) if f.name in inputs['excel']})
    files = verified_plan(previous, semester, excel,
                          wall, inputs['timeline'], lambda: datetime.fromisoformat(record['started']), True)
    return dict(files)['schedule']
