"""Additional group snapshots from the already checked common workbook and VK wall."""
from __future__ import annotations

import hashlib
import logging
from dataclasses import replace
from datetime import datetime
from scripts.domain import TZ
from scripts.group_context import GroupContext, GROUP_SPECS
from scripts.import_plan import ExcelCheck, WallCheck, PreviousSnapshots, Semester, requires_fallback, outage_plan, verified_plan, compatible_schedule
from scripts.storage import read_json
from scripts.validation import validate_entries, check_import_size
from scripts.vk_source import active_posts, in_semester, sync_history, fetch_known_posts
from scripts.vk_excel_history import load_excel_history
from scripts.xlsx_groups import extract_group

LOG = logging.getLogger('ioz231')
GROUP_PATHS = {group:spec['slug'] for group,spec in GROUP_SPECS.items() if group != 'ИОЗ-231'}

def paths_for(root, slug):
    return {'base': root/'data'/'groups'/slug/'base.json',
            'posts': root/'data'/'groups'/slug/'posts.json',
            'schedule': root/'docs'/'schedules'/(slug+'.json')}

def plan_groups(root, config, source, periods, now, blob, primary_wall, *, force=False, required=False, primary_entries=(), primary_scope=()):
    """Plan independently. No second wall download and no second workbook download."""
    result, failures = [], []
    found = {p['id']: p for p in primary_wall.looked_up}
    looked_up = set(found)
    # Fetch only missing old post IDs not already supplied by the shared wall.
    def lookup(ids):
        missing = [i for i in ids if i not in looked_up]
        if missing:
            for post in fetch_known_posts(missing):
                found[post['id']] = post
            looked_up.update(missing)
        return [found[i] for i in ids if i in found]
    for group, slug in GROUP_PATHS.items():
        paths = paths_for(root, slug)
        previous = semester = excel = wall = None
        try:
            base = read_json(paths['base'], {}, strict=True)
            posts = read_json(paths['posts'], {'group':group, 'items':[]}, strict=True)
            old = read_json(paths['schedule'], {}, strict=True)
            switching = config != base.get('semester')
            entries, pending, live, errors = [], None, False, []
            context = GroupContext(group, {})
            try:
                if blob is None:
                    raise ValueError('Workbook unavailable')
                entries, context, sheet = extract_group(blob, group, periods)
                if not switching:
                    check_import_size(base.get('entries', []), entries)
                live = True
                checksum = hashlib.sha256(blob).hexdigest()
                new_base = {'group':group, 'source':source, 'source_sheet':sheet, 'semester':config,
                            'sha256':checksum, 'imported_at':now.isoformat(), 'entries':entries,
                            'warnings':[], 'pairs':dict(context.pairs)}
                # Compare JSON-compatible pair maps, including lists after deserialization.
                old_pairs = {int(n):tuple(v) for n,v in base.get('pairs', {}).items()}
                if switching or base.get('entries') != entries or old_pairs != dict(context.pairs):
                    pending = new_base
                    if not switching and base.get('sha256') and base.get('imported_at') and old.get('excel_checked_at'):
                        pending['previous_excel_check'] = {'sha256':base['sha256'], 'imported_at':base['imported_at'],
                                                          'checked_at':old['excel_checked_at']}
            except (ValueError, TypeError, KeyError, OSError, IndexError) as exc:
                LOG.warning('%s Excel import rejected: %s', group, str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
                live, pending = False, None
                errors.append('Источник Excel: не удалось подтвердить таблицу группы')
                if switching or base.get('group') != group:
                    raise ValueError('No compatible group baseline') from None
                entries = validate_entries(base['entries'], periods, group=group)
                context = GroupContext(group, {int(n):tuple(v) for n,v in base.get('pairs', {}).items()})
            peer = primary_entries if live and group == 'ИОЗ-232' else []
            excel = ExcelCheck(entries, live, pending, [], errors, peer, hashlib.sha256(blob).hexdigest() if live else None,
                               primary_scope if peer else ())
            previous = PreviousSnapshots(base, posts, old, context)
            known = previous.known_posts
            history, relevant, warnings, wall_errors = known, active_posts(known, periods, context=context), [], []
            checked, ok, pending_history = False, False, None
            try:
                transport_ok = primary_wall.checked if primary_wall.transport_checked is None else primary_wall.transport_checked
                if not transport_ok:
                    raise ValueError('Shared wall unavailable')
                history, warnings = sync_history(known, primary_wall.originals, lookup, periods,
                                                applied_links=previous.applied_links(switching), context=context)
                relevant = active_posts(history, periods, context=context)
                checked = True
                ok = not any(p.get('state') == 'unavailable' and in_semester(p, periods) for p in history)
                pending_history = {'group':group, 'items':history}
            except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
                wall_errors.append('Не удалось подтвердить публикации ВК для группы')
                LOG.warning('%s VK check rejected: %s', group, type(exc).__name__)
            wall = WallCheck(history, relevant, ok, checked, pending_history, warnings, wall_errors)
            semester = Semester(config, source, periods, switching)
            if requires_fallback(semester, old, excel, wall, context=context):
                files = outage_plan(previous, semester, excel, wall, now, force)
            elif not live or not checked:
                raise ValueError('Both live sources required for initial snapshot')
            else:
                timeline = load_excel_history(root, pending or base, periods, group=group,
                                              path=str(paths['base'].relative_to(root))) if relevant and not switching else []
                files = verified_plan(previous, semester, excel, wall, timeline, lambda:datetime.now(TZ), force)
            candidate = dict(files).get('schedule', old)
            validate_entries(candidate['entries'], periods, group=group)
            if candidate.get('group') != group:
                raise ValueError('Unexpected group snapshot')
            if required and not (live and checked and ok and candidate.get('source_live') and candidate.get('vk_ok')):
                raise ValueError('Both sources must be verified for release')
            for name,value in files:
                paths[name].parent.mkdir(parents=True, exist_ok=True)
                result.append((paths[name], value))
            LOG.info('%s: %d validated lessons', group, len(candidate['entries']))
        except (ValueError, TypeError, KeyError, OSError, RuntimeError, IndexError) as exc:
            failures.append(group)
            LOG.warning('%s: previous files preserved (%s)', group, type(exc).__name__)
            if not required and previous is not None and semester is not None and excel is not None and wall is not None and compatible_schedule(semester, old, context=context):
                try:
                    fallback = outage_plan(previous, semester,
                                           replace(excel, live=False, pending=None, errors=excel.errors+['Источник Excel: ошибка проверки расписания группы']),
                                           replace(wall, ok=False, checked=False, pending=None), now, force)
                    result.extend((paths[name],value) for name,value in fallback)
                except (ValueError, KeyError, TypeError, OSError):
                    LOG.warning('%s: сохранён исходный файл без изменений', group)
    if failures and required:
        raise RuntimeError('Unverified groups: '+', '.join(failures))
    return result
