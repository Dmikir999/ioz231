"""First-check evidence. Capture the wall independently of the group filter."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import hashlib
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


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def source_receipt(post):
    return {k: post[k] for k in ('id', 'date', 'edited') if k in post} | {'digest': digest(post)}


def public_receipt(record):
    """Keep enough evidence for independent labels, without wall or Excel contents."""
    from scripts.vk_first_check import state
    schedule = record['schedule']

    def row(item, **extra):
        return dict(date=item['date'], state_digest=digest(state(dict(item, **extra))))

    def event(item):
        after = item['after']
        return dict(post_id=item['post_id'], lesson_id=item['lesson_id'],
                    before=row(item['before'], group='ИОЗ-231'),
                    after=dict(row(after, group='ИОЗ-231'), previous_date=after.get('previous_date'),
                               previous_time=after.get('previous_time')))

    payload = {k: record[k] for k in ('started', 'revision', 'wall_checked', 'excel_live',
                                      'code_tree', 'trigger', 'attempt')}
    payload.update(schema=2, originals=[source_receipt(p) for p in record['originals']],
                   schedule=dict(source_live=schedule['source_live'], vk_ok=schedule['vk_ok'],
                                 change_registry=[{k: r.get(k) for k in ('post_id', 'status', 'edited_at', 'retained')}
                                                  for r in schedule['change_registry']],
                                 entries=[row(r) for r in schedule['entries']],
                                 change_history=[event(e) for e in schedule['change_history']]))
    return payload


def write_observation(path, *, started, revision, previous, semester, excel, wall, timeline, result):
    raw = [public_original(p) for p in wall.originals
           if max(p.get('date', 0), p.get('edited', 0) or 0) >= started.timestamp() - 172800]
    record = dict(schema=1, started=started.isoformat(), revision=revision, originals=raw,
                  wall_checked=wall.checked, excel_live=excel.live, code_tree=os.getenv('VK_CODE_TREE', ''),
                  trigger=os.getenv('GITHUB_EVENT_NAME', 'local'), attempt=int(os.getenv('GITHUB_RUN_ATTEMPT', '1')))
    record['inputs'] = dict(approvals=list(wall.approvals), previous=dict(base=previous.base, posts=previous.posts, schedule=previous.schedule), config=semester.config, switching=semester.switching,
                            excel=asdict(excel), wall=[public_original(p) for p in wall.originals],
                            looked_up=[public_original(p) for p in wall.looked_up], timeline=timeline)
    record['schedule'] = result
    if os.getenv('VK_PUBLIC_RECEIPT') == '1':
        record = public_receipt(record)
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
    wall = WallCheck(history, active_posts(history, periods), ok, True, None, warnings, [], approvals=tuple(inputs.get('approvals', [])))
    excel = ExcelCheck(**{f.name: inputs['excel'][f.name] for f in fields(ExcelCheck) if f.name in inputs['excel']})
    files = verified_plan(previous, semester, excel,
                          wall, inputs['timeline'], lambda: datetime.fromisoformat(record['started']), True)
    return dict(files)['schedule']
