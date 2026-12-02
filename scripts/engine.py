"""Rebuilds the published ИОЗ-231 schedule with conservative VK post updates."""
from __future__ import annotations
import hashlib
import json
import logging
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from scripts.xlsx_reader import parse_xlsx
from scripts.domain import GROUP, MAIL, TZ, VK, parse_dates
# Expose the historical parser to the comparison tests; production uses vk_production.
from scripts.legacy_vk import apply_changes, detect_change
from scripts.mail_recovery import PUBLIC
from scripts.validation import validate_entries, check_import_size, check_times
from scripts.storage import read_json, write_json, write_snapshots
from scripts.publication import should_publish
from scripts.diagnostics import diagnostics
from scripts.vk_source import fetch_vk_posts, fetch_known_posts, sync_history, active_posts, retained_links, in_semester
from scripts.vk_excel_history import load_excel_history

ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'data'
DOCS=ROOT/'docs'
LOG=logging.getLogger('ioz231')
logging.basicConfig(level=logging.INFO,format='%(levelname)s: %(message)s')


def fetch_mail_xlsx(source, validate=None):
    from scripts.mail_recovery import recover
    direct=os.getenv('XLSX_DIRECT_URL','').strip() if source==MAIL else ''
    return recover(source,validate=validate,direct=direct)


def _semester():
    config = json.loads((ROOT / 'semester.json').read_text(encoding='utf-8'))
    source = config['source'].strip().rstrip('/')
    if not PUBLIC.fullmatch(source):
        raise ValueError('Укажите публичную ссылку Облака Mail на файл XLSX')
    periods = [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in config['periods']]
    if not periods or any(a > b for a, b in periods) or any(
        previous[1] >= current[0] for previous, current in zip(periods, periods[1:])
    ) or (periods[-1][1] - periods[0][0]).days >= 365:
        raise ValueError('Проверьте порядок и границы учебных периодов')
    return config, source, periods


def _load_excel(base, config, source, periods, switching, now, warnings, errors):
    saved_entries = base.get('entries', []) if base.get('group') == GROUP else []
    verified_blob = None
    verified = None

    def validate(blob):
        nonlocal verified_blob, verified
        live, parse_warnings = parse_xlsx(blob, config['sheet'], periods, layout=config.get('layout'))
        live = validate_entries(live, periods)
        if not switching:
            check_import_size(saved_entries, live)
        if switching and parse_warnings:
            raise ValueError('Проверьте новую таблицу: ' + '; '.join(parse_warnings[:3]))
        verified_blob, verified = blob, (live, parse_warnings)
        return verified

    try:
        blob = fetch_mail_xlsx(source, validate=validate)
        entries, parse_warnings = verified if blob is verified_blob and verified is not None else validate(blob)
    except Exception as exc:
        if switching:
            raise RuntimeError('Семестр не подключён. Сохранена предыдущая публикация: ' + str(exc)) from exc
        errors.append('Источник Excel: ' + str(exc))
        if not saved_entries:
            LOG.error('No verified baseline and Mail unavailable: %s', exc)
        else:
            LOG.warning('Using saved verified baseline: %s', exc)
        warnings.extend(base.get('warnings', []))
        return saved_entries, None, False

    warnings.extend(parse_warnings)
    if switching or base.get('entries') != entries or base.get('warnings', []) != parse_warnings:
        # Keep only verified rows for this group, never the source workbook.
        new_base = {
            'group': GROUP, 'source': source, 'source_sheet': config['sheet'],
            'semester': config, 'sha256': hashlib.sha256(blob).hexdigest(),
            'imported_at': now.isoformat(), 'entries': entries, 'warnings': list(parse_warnings),
        }
        LOG.info('Updated source XLSX from Cloud Mail: %d lessons', len(entries))
        return entries, new_base, True
    return entries, None, True


def _load_vk(known, periods, prior_links, warnings, errors):
    history = known
    pending_history = None
    try:
        since = int(datetime.combine(periods[0][0] - timedelta(days=30), datetime.min.time(), tzinfo=TZ).timestamp())
        history, history_warnings = sync_history(
            known, fetch_vk_posts(since=since), fetch_known_posts, periods, applied_links=prior_links,
        )
        relevant = active_posts(history, periods)
        warnings.extend(history_warnings)
        pending_history = {'group': GROUP, 'items': history}
        vk_ok = not any(post.get('state') == 'unavailable' and in_semester(post, periods) for post in history)
        return history, relevant, pending_history, vk_ok
    except Exception as exc:
        # Only known operational messages are suitable for publication in the logs.
        safe_reasons = (
            'Не задан VK_TOKEN', 'VK не подтвердил запрос',
            'История VK изменилась или неполна', 'Разрыв страниц VK',
            'Стена VK изменилась во время проверки',
            'Превышен предел восстановления истории VK',
        )
        errors.append('VK: ' + type(exc).__name__)
        relevant = active_posts(known, periods)
        reason = str(exc) if type(exc) is RuntimeError and str(exc) in safe_reasons else 'transport_or_validation_failure'
        LOG.warning('VK unavailable: %s; reason=%s', type(exc).__name__, reason)
        return history, relevant, pending_history, False


def run():
    DATA.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TZ)
    base_path = DATA / 'base.json'
    posts_path = DATA / 'posts.json'
    destination = DOCS / 'schedule.json'
    base = read_json(base_path, {}, strict=True)
    config, source, periods = _semester()
    switching = config != base.get('semester')
    warnings, errors = [], []
    entries, pending_base, source_live = _load_excel(base, config, source, periods, switching, now, warnings, errors)
    posts_history = read_json(posts_path, {'group': GROUP, 'items': []}, strict=True)
    known = posts_history.get('items', []) if posts_history.get('group') == GROUP else []
    old = read_json(destination, {}, strict=True)
    if (pending_base and not switching and base.get('sha256') and base.get('imported_at')
            and old.get('group') == GROUP and old.get('source') == source
            and old.get('periods') == config['periods'] and old.get('excel_checked_at')):
        pending_base['previous_excel_check'] = {
            'sha256': base['sha256'], 'imported_at': base['imported_at'],
            'checked_at': old['excel_checked_at'],
        }
    prior_links=old.get('applied_change_links',[]) if not switching and old.get('group')==GROUP else []
    history, relevant, pending_history, vk_ok = _load_vk(known, periods, prior_links, warnings, errors)
    # Only the verified production adapter can modify published VK lesson rows.
    from scripts.vk_production import apply_verified_changes
    previous_base=base.get('entries',[]) if not switching and base.get('group')==GROUP else []
    previous_schedule=old.get('entries',[]) if not switching and old.get('group')==GROUP and old.get('periods')==config['periods'] else []
    from scripts.vk_registry import build_registry
    change_history=[]; outcomes={}
    excel_history = load_excel_history(ROOT, pending_base or base, periods) if relevant and not switching else []
    processed,notices,applied=apply_verified_changes(entries,relevant,periods,
        previous_base=previous_base,previous_schedule=previous_schedule,journal=change_history,outcomes=outcomes,
        excel_history=excel_history)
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
        write_json(destination, fallback)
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
             'warnings':warnings,'errors':errors}
    payload['diagnostics']=diagnostics(payload,now)
    # Never overwrite a published snapshot with an empty candidate.
    if not entries:raise SystemExit('Не найдено безопасного расписания ИОЗ-231')
    # Do not advance source snapshots until the entire candidate passed validation.
    snapshots=[]
    if pending_base is not None:snapshots.append((base_path, pending_base))
    if pending_history is not None and pending_history!=posts_history:snapshots.append((posts_path, pending_history))
    if should_publish(old, payload, now, force=os.getenv('FORCE_SNAPSHOT')=='1'):
        snapshots.append((destination,payload))
    else:
        LOG.info('Unchanged schedule; timestamp-only publication deferred until 15-minute heartbeat')
    write_snapshots(snapshots)
    LOG.info('Source check completed at %s: Excel=%s VK=%s', now.isoformat(), source_live, vk_ok)
    LOG.info('Loaded %d ИОЗ-231 lessons, %d applied changes, %d review notices',len(entries),len(applied),len(notices))


if __name__=='__main__':run()
