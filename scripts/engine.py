"""Rebuilds the published ИОЗ-231 schedule with conservative VK post updates."""
from __future__ import annotations
import hashlib
import json
import logging
import os
import re
from datetime import datetime, date, timezone, timedelta
from functools import lru_cache
from pathlib import Path

from scripts.xlsx_reader import parse_xlsx
from scripts.domain import (GROUP, TZ, MAIL, VK, GROUP_RE, ANY_GROUP_RE, DATE_RE, TIME_RE,
                            MONTH_RE, WEEKDAYS, PAIR_TIMES, _norm, _target, parse_dates, parse_time, _set_room)
from scripts.legacy_vk import detect_change, apply_changes, apply_numbered_transfer, teacher_room_change
from scripts.validation import validate_entries, check_import_size, check_times
from scripts.storage import read_json, write_json, write_snapshots
from scripts.publication import should_publish
from scripts.diagnostics import diagnostics
from scripts.vk_source import (
    fetch_vk_history as fetch_vk_posts, fetch_known_posts, sync_history,
    active_posts, retained_links, in_semester, guard_rejected_revisions,
)
from scripts.vk_excel_history import load_excel_history
from scripts.vk_retry import retry_queue

ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'data'
DOCS=ROOT/'docs'
LOG=logging.getLogger('ioz231')
logging.basicConfig(level=logging.INFO,format='%(levelname)s: %(message)s')


def fetch_mail_xlsx(source, validate=None):
    from scripts.mail_recovery import recover
    direct=os.getenv('XLSX_DIRECT_URL','').strip() if source==MAIL else ''
    return recover(source,validate=validate,direct=direct)


def run():
    DATA.mkdir(parents=True,exist_ok=True);DOCS.mkdir(parents=True,exist_ok=True)
    now=datetime.now(TZ)
    base=read_json(DATA/'base.json',{},strict=True)
    config = json.loads((ROOT/'semester.json').read_text(encoding='utf-8'))
    source = config['source'].strip().rstrip('/')
    if not re.fullmatch(r'https://cloud\.mail\.ru/public/[\w-]+/[\w-]+', source):
        raise ValueError('Укажите публичную ссылку Облака Mail на файл XLSX')
    periods = [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in config['periods']]
    if not periods or any(a > b for a, b in periods) or any(
        previous[1] >= current[0] for previous, current in zip(periods, periods[1:])
    ) or (periods[-1][1] - periods[0][0]).days >= 365:
        raise ValueError('Проверьте порядок и границы учебных периодов')
    switching = config != base.get('semester')
    entries=base.get('entries',[])
    if base.get('group')!=GROUP:entries=[]
    warnings=[];errors=[];source_live=False
    pending_base=None; pending_history=None
    try:
        # Recovery checks each candidate before returning the accepted workbook.
        @lru_cache(maxsize=1)
        def validate(blob):
            live,parse_warnings=parse_xlsx(blob, config['sheet'], periods, layout=config.get('layout'))
            live = validate_entries(live, periods)
            if not switching:
                check_import_size(entries, live)
            if switching and parse_warnings:
                raise ValueError('Проверьте новую таблицу: ' + '; '.join(parse_warnings[:3]))
            return live,parse_warnings
        blob=fetch_mail_xlsx(source,validate=validate)
        live,parse_warnings=validate(blob)
        entries=live;warnings.extend(parse_warnings);source_live=True
        checksum=hashlib.sha256(blob).hexdigest()
        # Save a GROUP-ONLY cached version, never the entire XLSX of other students.
        new_base={'group':GROUP,'source':source,'source_sheet':config['sheet'],'semester':config,'sha256':checksum,
                  'imported_at':now.isoformat(),'entries':entries,'warnings':list(parse_warnings)}
        if switching or base.get('entries') != entries or base.get('warnings',[]) != parse_warnings:
            pending_base=new_base
            LOG.info('Updated source XLSX from Cloud Mail: %d lessons',len(entries))
    except Exception as exc:
        if switching:
            raise RuntimeError('Семестр не подключён. Сохранена предыдущая публикация: ' + str(exc)) from exc
        errors.append('Источник Excel: '+str(exc))
        if not entries:LOG.error('No verified baseline and Mail unavailable: %s',exc)
        else:LOG.warning('Using saved verified baseline: %s',exc)
        warnings.extend(base.get('warnings',[]))
    posts_history=read_json(DATA/'posts.json',{'group':GROUP,'items':[]},strict=True)
    known=posts_history.get('items',[]) if posts_history.get('group')==GROUP else []
    old=read_json(DOCS/'schedule.json',{},strict=True)
    if (pending_base and not switching and base.get('sha256') and base.get('imported_at')
            and old.get('group') == GROUP and old.get('source') == source
            and old.get('periods') == config['periods'] and old.get('excel_checked_at')):
        pending_base['previous_excel_check'] = {
            'sha256': base['sha256'], 'imported_at': base['imported_at'],
            'checked_at': old['excel_checked_at'],
        }
    prior_links=old.get('applied_change_links',[]) if not switching and old.get('group')==GROUP else []
    history=known
    vk_ok=False
    wall_checked=False
    try:
        since=int(datetime.combine(periods[0][0]-timedelta(days=30), datetime.min.time(), tzinfo=TZ).timestamp())
        history, history_warnings=sync_history(known, fetch_vk_posts(since=since), fetch_known_posts, periods, applied_links=prior_links)
        relevant=active_posts(history, periods)
        warnings.extend(history_warnings)
        pending_history={'group':GROUP,'items':history}
        vk_ok=not any(p.get('state')=='unavailable' and in_semester(p,periods) for p in history)
        wall_checked=True
    except Exception as exc:
        # Avoid publishing API URLs or credentials from exception messages.
        errors.append('VK: '+type(exc).__name__)
        relevant=active_posts(known, periods)
        LOG.warning('VK unavailable: %s; reason=%s', type(exc).__name__,
                    str(exc) if isinstance(exc, RuntimeError) and str(exc) in (
                        'Не задан VK_TOKEN', 'VK не подтвердил запрос',
                        'История VK изменилась или неполна', 'Разрыв страниц VK',
                        'Стена VK изменилась во время проверки',
                        'Превышен предел восстановления истории VK') else 'transport_or_validation_failure')
    # Do not publish a new decision based on an old VK or Excel snapshot.
    # A complete wall scan may still warn about a single unavailable bulletin;
    # revision/retention guards below handle those without freezing other posts.
    compatible=(not switching and old.get('group')==GROUP and old.get('periods')==config['periods']
                and old.get('source') in (None,source) and old.get('entries'))
    queue_before=old.get('vk_retry_queue',[]) if compatible else []

    def queue_inputs(items):
        active=active_posts(items,periods)
        seen={p['id'] for p in active}
        return active+[p for p in items if p.get('state')=='unavailable' and p.get('id') not in seen
                       and in_semester(p,periods)]

    if compatible and not (source_live and wall_checked):
        message='Сохранено последнее подтверждённое расписание; новые замены ждут сверки источников.'
        # Keep source caches at the last accepted pair. Do not advance their
        # proof timestamps when a different snapshot is only in memory.
        clocks=check_times(old,now,source_live and pending_base is None,
                           vk_ok and pending_history==posts_history)
        fallback={**old,**clocks,'source_live':source_live,'vk_ok':vk_ok,
                  'warnings':list(dict.fromkeys([message,*warnings])),'errors':errors,
                  'vk_retry_queue':retry_queue(queue_before,queue_inputs(history),[],entries,now,verified=False,
                                               registry=old.get('change_registry',[]),prior_posts=known)}
        fallback['diagnostics']=diagnostics(fallback,now)
        validate_entries(fallback['entries'],periods)
        if should_publish(old,fallback,now,force=os.getenv('FORCE_SNAPSHOT')=='1'):
            write_snapshots([(DOCS/'schedule.json',fallback)])
        LOG.warning('%s',message)
        return
    # Only the verified production adapter can modify published VK lesson rows.
    from scripts.vk_production import apply_verified_changes
    previous_base=base.get('entries',[]) if not switching and base.get('group')==GROUP else []
    previous_schedule=old.get('entries',[]) if not switching and old.get('group')==GROUP and old.get('periods')==config['periods'] else []
    from scripts.vk_registry import build_registry
    excel_history = load_excel_history(ROOT, pending_base or base, periods) if relevant and not switching else []

    def replay(items):
        changes, outcomes = [], {}
        result, notices, links = apply_verified_changes(entries,items,periods,
            previous_base=previous_base,previous_schedule=previous_schedule,journal=changes,outcomes=outcomes,
            excel_history=excel_history)
        return result,notices,links,changes,outcomes

    processed,notices,applied,change_history,outcomes=replay(relevant)
    history,revision_warnings=guard_rejected_revisions(known,history,prior_links,applied,periods)
    if revision_warnings:
        warnings.extend(revision_warnings)
        vk_ok=False
        pending_history={'group':GROUP,'items':history}
        processed,notices,applied,change_history,outcomes=replay(active_posts(history,periods))
    # If an unavailable previously applied bulletin cannot be replayed safely,
    # do not silently publish a reverted timetable or advance either source cache.
    lost=retained_links(history,periods)-set(applied)
    if lost:
        if switching or not old.get('entries') or not lost.issubset(set(prior_links)):
            raise RuntimeError('Невозможно безопасно восстановить ранее применённые изменения VK')
        message='Сохранено предыдущее расписание: не удалось повторно применить '+', '.join(sorted(lost))
        fallback={**old,'source_live':False,'vk_ok':False,
                  'warnings':list(dict.fromkeys([message]+warnings+old.get('warnings',[]))),
                  'errors':list(dict.fromkeys(errors+old.get('errors',[])))}
        fallback['diagnostics']=diagnostics(fallback,datetime.now(TZ))
        validate_entries(fallback['entries'],periods)
        write_json(DOCS/'schedule.json',fallback)
        LOG.warning('%s',message)
        return
    processed=validate_entries(processed,periods)
    # Preserve the daily legacy version stamp, while publishing exact source check times.
    now=datetime.now(TZ)
    day=now.date().isoformat()
    stamp=old.get('updated_at') or now.isoformat()
    if not stamp.startswith(day):stamp=now.isoformat()
    payload={'schema_version':1,'group':GROUP,'updated_at':stamp,**check_times({} if switching else old,now,source_live,vk_ok),'source':source,'vk':VK,
             'semester_start':periods[0][0].isoformat(),'semester_end':periods[-1][1].isoformat(),
             'periods':config['periods'],
             'status':'ok' if entries else 'unavailable',
             'source_ok':bool(entries),'source_live':source_live,'vk_ok':vk_ok,
             'entries':processed,'notices':notices,
             'applied_change_links':sorted(set(applied)),
             'change_history':change_history,
             'change_registry':build_registry(history,periods,applied,notices,change_history,outcomes),
               'vk_retry_queue':retry_queue(queue_before,queue_inputs(history),notices,entries,now,
                                           verified=source_live and wall_checked,
                                           registry=old.get('change_registry',[]),prior_posts=known),
             'warnings':warnings,'errors':errors}
    payload['diagnostics']=diagnostics(payload,now)
    destination=DOCS/'schedule.json'
    # Never overwrite a published snapshot with an empty candidate.
    if not entries:raise SystemExit('Не найдено безопасного расписания ИОЗ-231')
    # Do not advance source snapshots until the entire candidate passed validation.
    snapshots=[]
    if pending_base is not None:snapshots.append((DATA/'base.json',pending_base))
    if pending_history is not None and pending_history!=posts_history:snapshots.append((DATA/'posts.json',pending_history))
    if should_publish(old, payload, now, force=os.getenv('FORCE_SNAPSHOT')=='1'):
        snapshots.append((destination,payload))
    else:
        LOG.info('Unchanged schedule; timestamp-only publication deferred until 15-minute heartbeat')
    write_snapshots(snapshots)
    LOG.info('Source check completed at %s: Excel=%s VK=%s', now.isoformat(), source_live, vk_ok)
    LOG.info('Loaded %d ИОЗ-231 lessons, %d applied changes, %d review notices',len(entries),len(applied),len(notices))
 

if __name__=='__main__':run()
