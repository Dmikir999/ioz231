"""Rebuilds the published ИОЗ-231 schedule with conservative VK post updates."""
from __future__ import annotations
import hashlib
import json
import logging
import os
import re
from datetime import datetime, date, timezone, timedelta
from functools import lru_cache
from dataclasses import replace
from pathlib import Path

from scripts.xlsx_reader import parse_xlsx
from scripts.domain import (GROUP, TZ, MAIL, VK, GROUP_RE, ANY_GROUP_RE, DATE_RE, TIME_RE,
                            MONTH_RE, WEEKDAYS, PAIR_TIMES, _norm, _target, parse_dates, parse_time, _set_room)
from scripts.legacy_vk import detect_change, apply_changes, apply_numbered_transfer, teacher_room_change
from scripts.validation import validate_entries, check_import_size, check_times
from scripts.storage import read_json, write_json, write_snapshots
from scripts.import_plan import (ExcelCheck, WallCheck, PreviousSnapshots, Semester,
                                 requires_fallback, outage_plan, verified_plan, compatible_schedule)
from scripts.diagnostics import diagnostics
from scripts.vk_source import (
    fetch_vk_history as fetch_vk_posts, fetch_known_posts, sync_history,
    active_posts, retained_links, in_semester, guard_rejected_revisions, checked_items,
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


def read_semester():
    config = json.loads((ROOT/'semester.json').read_text(encoding='utf-8'))
    source = config['source'].strip().rstrip('/')
    if not re.fullmatch(r'https://cloud\.mail\.ru/public/[\w-]+/[\w-]+', source):
        raise ValueError('Укажите публичную ссылку Облака Mail на файл XLSX')
    periods = [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in config['periods']]
    if not periods or any(a > b for a, b in periods) or any(
        previous[1] >= current[0] for previous, current in zip(periods, periods[1:])
    ) or (periods[-1][1] - periods[0][0]).days >= 365:
        raise ValueError('Проверьте порядок и границы учебных периодов')
    return config, source, periods


def read_excel(base, config, source, periods, switching, now, *, workbook=None):
    entries=base.get('entries',[])
    if base.get('group')!=GROUP:entries=[]
    warnings=[];errors=[];source_live=False
    pending_base=None
    checksum=None
    neighbor=[]
    try:
        # Recovery checks each candidate before returning the accepted workbook.
        @lru_cache(maxsize=1)
        def validate_primary(blob):
            neighbor, scope = [], []
            live,parse_warnings=parse_xlsx(blob, config['sheet'], periods, layout=config.get('layout'),
                                           neighbor_entries=neighbor, scope_evidence=scope)
            live = validate_entries(live, periods)
            if not switching:
                check_import_size(entries, live)
            if switching and parse_warnings:
                raise ValueError('Проверьте новую таблицу: ' + '; '.join(parse_warnings[:3]))
            return live,parse_warnings,neighbor,scope
        def validate(blob):
            try:
                return validate_primary(blob)
            except (ValueError, KeyError, TypeError, IndexError):
                if workbook is None:
                    raise
                # A valid workbook may change just the primary group's layout.
                from scripts.additional_groups import GROUP_PATHS
                from scripts.xlsx_groups import extract_group
                for group in GROUP_PATHS:
                    try:
                        extract_group(blob, group, periods)
                        return None
                    except (ValueError, KeyError, TypeError, IndexError):
                        continue
                raise
        blob=fetch_mail_xlsx(source,validate=validate)
        if workbook is not None:
            workbook.append(blob)
        live,parse_warnings,neighbor,scope=validate_primary(blob)
        entries=live;warnings.extend(parse_warnings);source_live=True
        checksum=hashlib.sha256(blob).hexdigest()
        # Save a GROUP-ONLY cached version, never the entire XLSX of other students.
        new_base={'group':GROUP,'source':source,'source_sheet':config['sheet'],'semester':config,'sha256':checksum,
                  'imported_at':now.isoformat(),'entries':entries,'warnings':list(parse_warnings)}
        if switching or base.get('entries') != entries or base.get('warnings',[]) != parse_warnings:
            pending_base=new_base
            LOG.info('Updated source XLSX from Cloud Mail: %d lessons',len(entries))
    except Exception as exc:
        if switching and workbook is None:
            raise RuntimeError('Семестр не подключён. Сохранена предыдущая публикация: ' + str(exc)) from exc
        errors.append('Источник Excel: '+str(exc))
        if not entries:LOG.error('No verified baseline and Mail unavailable: %s',exc)
        else:LOG.warning('Using saved verified baseline: %s',exc)
        warnings.extend(base.get('warnings',[]))
    return ExcelCheck(entries, source_live, pending_base, warnings, errors, neighbor if source_live else [], checksum if source_live else None,
                      scope if source_live and not warnings else [])


def read_vk(known, periods, prior_links):
    warnings, errors = [], []
    pending_history = None
    history=known
    vk_ok=False
    wall_checked=False
    transport_checked=False
    originals=[]
    looked_up=[]
    def lookup(ids):
        found = fetch_known_posts(ids)
        looked_up.extend(found)
        return found
    try:
        since=int(datetime.combine(periods[0][0]-timedelta(days=30), datetime.min.time(), tzinfo=TZ).timestamp())
        originals=checked_items(fetch_vk_posts(since=since))
        if len({p['id'] for p in originals}) != len(originals):
            raise ValueError('Повторяющиеся публикации VK')
        transport_checked=True
        history, history_warnings=sync_history(known, originals, lookup, periods, applied_links=prior_links)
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
    return WallCheck(history, relevant, vk_ok, wall_checked, pending_history, warnings, errors, originals, looked_up, transport_checked)


def run(*, include_groups=False, require_groups=False):
    DATA.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TZ)
    base = read_json(DATA/'base.json', {}, strict=True)
    config, source, periods = read_semester()
    switching = config != base.get('semester')
    workbook = []
    excel = (read_excel(base, config, source, periods, switching, now, workbook=workbook)
             if include_groups else read_excel(base, config, source, periods, switching, now))
    posts_history=read_json(DATA/'posts.json',{'group':GROUP,'items':[]},strict=True)
    old=read_json(DOCS/'schedule.json',{},strict=True)
    pending_base = excel.pending
    if (pending_base and not switching and base.get('sha256') and base.get('imported_at')
            and old.get('group') == GROUP and old.get('source') == source
            and old.get('periods') == config['periods'] and old.get('excel_checked_at')):
        pending_base['previous_excel_check'] = {
            'sha256': base['sha256'], 'imported_at': base['imported_at'],
            'checked_at': old['excel_checked_at'],
        }
    previous = PreviousSnapshots(base, posts_history, old)
    wall = read_vk(previous.known_posts, periods, previous.applied_links(switching))
    semester = Semester(config, source, periods, switching)
    force = os.getenv('FORCE_SNAPSHOT') == '1'
    timeline = []
    primary_failed = False
    decisions = {}
    saved = {}
    verdict_path = DATA/'vk-approvals.json'
    try:
        if include_groups and switching and not excel.live:
            raise RuntimeError('Не подтверждён новый семестр ИОЗ-231')
        if requires_fallback(semester, old, excel, wall):
            files = outage_plan(previous, semester, excel, wall, now, force)
        else:
            timeline = load_excel_history(ROOT, pending_base or base, periods) if wall.relevant and not switching else []
            if os.getenv('VK_HYBRID_LIVE') == '1' and excel.live and wall.checked:
                from scripts.vk_live import approvals
                from scripts.vk_meter import load_state
                saved = load_state(verdict_path)
                if saved is not None:
                    decisions = dict(saved)
                    wall = replace(wall, approvals=approvals(wall.relevant, decisions, allow_calls=wall.ok))
            files = verified_plan(previous, semester, excel, wall, timeline, lambda: datetime.now(TZ), force)
        if require_groups:
            candidate = dict(files).get('schedule', old)
            if not (excel.live and wall.checked and candidate.get('source_live') and candidate.get('vk_ok')):
                raise RuntimeError('Не подтверждены оба источника ИОЗ-231')
    except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError, SystemExit) as exc:
        if not include_groups or require_groups:
            raise
        primary_failed = True
        LOG.warning('ИОЗ-231: обработка остановлена, продолжаем проверку других групп (%s)', type(exc).__name__)
        files = []
        if compatible_schedule(semester, old):
            try:
                files = outage_plan(previous, semester,
                                    replace(excel, live=False, pending=None, errors=excel.errors+['Источник Excel: ошибка проверки ИОЗ-231']),
                                    replace(wall, ok=False, checked=False, pending=None), now, force)
            except (ValueError, KeyError, TypeError):
                LOG.warning('ИОЗ-231: сохранён исходный файл без изменений')

    paths = {'base': DATA/'base.json', 'posts': DATA/'posts.json', 'schedule': DOCS/'schedule.json'}
    staged = [(paths[name], value) for name, value in files]
    if include_groups:
        from scripts.additional_groups import plan_groups
        staged.extend(plan_groups(ROOT, config, source, periods, now, workbook[0] if workbook else None,
                                  wall, force=force, required=require_groups, primary_scope=excel.scope_evidence,
                                  primary_entries=excel.entries if excel.live and not excel.warnings else ()))
    if not primary_failed and saved is not None and decisions != saved:
        staged.append((verdict_path, decisions))
    write_snapshots(staged)
    if not primary_failed and (path := os.getenv('VK_OBSERVATION_PATH')):
        from scripts.vk_observation import write_observation
        try:
            write_observation(path, started=now, revision=os.environ.get('VK_IMPORT_REVISION', ''),
                              previous=previous, semester=semester, excel=excel, wall=wall,
                              timeline=timeline, result=dict(files).get('schedule', old))
        except (ValueError, TypeError, OSError) as exc:
            LOG.warning('Не удалось сохранить материалы независимой проверки: %s', type(exc).__name__)


if __name__ == '__main__':
    run(include_groups=True, require_groups=os.getenv('MGPU_REQUIRE_GROUPS') == '1')
