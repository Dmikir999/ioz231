"""Production adapter: conservative, atomic VK operations and compatible JSON."""
from __future__ import annotations
import copy
from datetime import datetime
from scripts import domain as old
from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_language import parse_post, date_values
from scripts.vk_reconcile import reconcile

HISTORY_FIELDS=('date','time','end','room','cancelled','subject','teacher','kind',
                'previous_date','previous_time','previous_room','previous_teacher','change_url','changed')


def lesson_state(row):
    return {key:row.get(key) for key in HISTORY_FIELDS}


def change_events(before,after,post,url):
    """Deterministic per-bulletin journal, committed only after atomic acceptance."""
    originals={e['id']:e for e in before}
    events=[]
    for e in sorted(after,key=lambda row:row['id']):
        old_state=lesson_state(originals[e['id']])
        new_state=lesson_state(e)
        if old_state!=new_state:
            events.append({'lesson_id':e['id'],'post_id':post['id'],'url':url,
                           'published_at':post['date'],'edited_at':post.get('edited',0),
                           'before':old_state,'after':new_state})
    return events


def apply_verified_changes(entries,posts,periods=None,*,previous_base=(),previous_schedule=(),journal=None,outcomes=None,
                           excel_history=(), neighbor=(), context=DEFAULT_CONTEXT, approvals=(), scope_evidence=()):
    if any(row.get('group') != context.group for row in entries):
        raise ValueError('Смешанные данные групп')
    schedule=copy.deepcopy(entries);notices=[];applied=[]
    events=[]
    timeline = sorted(excel_history, key=lambda snapshot: snapshot[0])
    unique={}
    for p in posts:
        if not isinstance(p.get('id'),int):continue
        key=(p.get('owner_id'),p['id'])
        if key not in unique or p.get('edited',0)>=unique[key].get('edited',0):unique[key]=p
    for p in sorted(unique.values(),key=lambda x:(x.get('date',0),x['id'])):
        if not context.mentions(p.get('text','')):continue
        url=f"https://vk.com/wall{p.get('owner_id','')}_{p['id']}"
        try:
            candidate,report=reconcile(schedule,p,periods,previous_base=previous_base,previous_schedule=previous_schedule,
                                       excel_history=timeline, neighbor=neighbor, context=context, approvals=approvals)
            originals = schedule
            if report['status']=='review' and scope_evidence and context == DEFAULT_CONTEXT:
                from scripts.vk_partial import recover_scoped_transfer
                recovered = recover_scoped_transfer(schedule, p, periods, timeline, scope_evidence, unique.values())
                if recovered:
                    originals, candidate, report = recovered
            if report['status']=='review' and scope_evidence and context.group == 'ИОЗ-232':
                from scripts.vk_reviewed import reviewed_transfer
                recovered = reviewed_transfer(schedule, p, periods, scope_evidence, unique.values(), context)
                if recovered:
                    originals, candidate, report = recovered
            if report['status']=='applicable':
                # Include only independently verified workbook rows in the identity check.
                before=sorted(e['id'] for e in originals)
                after=sorted(e['id'] for e in candidate)
                if before!=after:raise ValueError('Нарушена идентичность занятий')
                events.extend(change_events(originals,candidate,p,url))
                schedule=candidate;applied.append(url);continue
            if report['status'] in ('irrelevant','confirmed'):
                if outcomes is not None:outcomes[url]=report['status']
                continue
            reason=report.get('reason') or '; '.join(x.get('reason','') for x in report['operations'] if x['status']=='review')
        except (ValueError,TypeError,KeyError,IndexError,OverflowError) as exc:
            reason='Не удалось безопасно обработать публикацию: '+type(exc).__name__
            if outcomes is not None:outcomes[url]='error'
        try:lesson_dates=date_values(p.get('text',''),p.get('date') or datetime.now(old.TZ).timestamp())
        except (ValueError,TypeError,OverflowError,OSError):lesson_dates=[]
        notices.append({'post_id':p['id'],'post_owner':p.get('owner_id',0),'text':old._norm(p.get('text',''))[:600],
                        'timestamp':p.get('date',0),'edited':p.get('edited',0),'url':url,
                        'status':'review','reason':reason or 'Требуется сверка',
                        'lesson_dates':lesson_dates})
    schedule.sort(key=lambda e:(e['date'],e['time'],e['subject']))
    if journal is not None:
        journal.extend(events)
    return schedule,notices,applied
