"""Plan an import against already collected evidence. No network or filesystem I/O."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import logging

from scripts.domain import GROUP, VK
from scripts.group_context import DEFAULT_CONTEXT
from scripts.diagnostics import diagnostics
from scripts.publication import should_publish
from scripts.validation import check_times, validate_entries
from scripts.vk_production import apply_verified_changes
from scripts.vk_confirmed import already_reflected
from scripts.vk_registry import build_registry
from scripts.vk_retry import retry_queue
from scripts.vk_source import active_posts, in_semester, retained_links, guard_rejected_revisions

LOG = logging.getLogger('ioz231')


def validate_group(entries, periods, context):
    return validate_entries(entries, periods) if context.group == GROUP else validate_entries(entries, periods, group=context.group)


@dataclass(frozen=True)
class Semester:
    config: dict
    source: str
    periods: list[tuple[date, date]]
    switching: bool


@dataclass(frozen=True)
class PreviousSnapshots:
    base: dict
    posts: dict
    schedule: dict
    context: object = DEFAULT_CONTEXT

    @property
    def known_posts(self):
        return self.posts.get('items', []) if self.posts.get('group') == self.context.group else []

    def applied_links(self, switching):
        return (
            self.schedule.get('applied_change_links', [])
            if not switching and self.schedule.get('group') == self.context.group
            else []
        )


@dataclass(frozen=True)
class ExcelCheck:
    entries: list
    live: bool
    pending: dict | None
    warnings: list
    errors: list
    neighbor: tuple | list = ()
    workbook_sha256: str | None = None
    scope_evidence: tuple | list = ()


@dataclass(frozen=True)
class WallCheck:
    history: list
    relevant: list
    ok: bool
    checked: bool
    pending: dict | None
    warnings: list
    errors: list
    originals: tuple | list = ()
    looked_up: tuple | list = ()
    transport_checked: bool | None = None
    approvals: tuple = ()


def compatible_schedule(semester, old, *, context=DEFAULT_CONTEXT):
    return (
        not semester.switching
        and old.get('group') == context.group
        and old.get('periods') == semester.config['periods']
        and old.get('source') in (None, semester.source)
        and bool(old.get('entries'))
    )


def requires_fallback(semester, old, excel, wall, *, context=DEFAULT_CONTEXT):
    return compatible_schedule(semester, old, context=context) and not (excel.live and wall.checked)


def queue_inputs(items, periods, *, context=DEFAULT_CONTEXT):
    active = active_posts(items, periods, context=context)
    seen = {p['id'] for p in active}
    return active + [
        p
        for p in items
        if p.get('state') == 'unavailable' and p.get('id') not in seen and in_semester(p, periods)
    ]


def outage_plan(previous, semester, excel, wall, now, force):
    context = previous.context
    old = previous.schedule
    message = 'Сохранено последнее подтверждённое расписание; новые замены ждут сверки источников.'
    clocks = check_times(
        old, now, excel.live and excel.pending is None, wall.ok and wall.pending == previous.posts
    )
    fallback = {
        **old,
        **clocks,
        'source_live': excel.live,
        'vk_ok': wall.ok,
        'warnings': list(dict.fromkeys([message, *excel.warnings, *wall.warnings])),
        'errors': excel.errors + wall.errors,
        'vk_retry_queue': retry_queue(
            old.get('vk_retry_queue', []),
            queue_inputs(wall.history, semester.periods, context=context),
            [],
            excel.entries,
            now,
            verified=False,
            registry=old.get('change_registry', []),
            prior_posts=previous.known_posts,
            context=context,
        ),
    }
    fallback['diagnostics'] = diagnostics(fallback, now)
    validate_group(fallback['entries'], semester.periods, context)
    LOG.warning('%s', message)
    return [('schedule', fallback)] if should_publish(old, fallback, now, force=force) else []


def verified_plan(previous, semester, excel, wall, excel_history, clock, force):
    context = previous.context
    base, posts_history, old = previous.base, previous.posts, previous.schedule
    config, source, periods = semester.config, semester.source, semester.periods
    switching = semester.switching
    entries = excel.entries
    history, vk_ok, pending_history = wall.history, wall.ok, wall.pending
    warnings = excel.warnings + wall.warnings
    errors = excel.errors + wall.errors
    known = previous.known_posts
    prior_links = previous.applied_links(switching)
    queue_before = old.get('vk_retry_queue', []) if compatible_schedule(semester, old, context=context) else []
    previous_base = base.get('entries', []) if not switching and base.get('group') == context.group else []
    previous_schedule = (
        old.get('entries', [])
        if not switching and old.get('group') == context.group and old.get('periods') == config['periods']
        else []
    )

    def replay(items):
        changes, outcomes = [], {}
        result, notices, links = apply_verified_changes(
            entries,
            items,
            periods,
            previous_base=previous_base,
            previous_schedule=previous_schedule,
            journal=changes,
            outcomes=outcomes,
            excel_history=excel_history,
            neighbor=excel.neighbor,
            context=context,
            approvals=wall.approvals,
            scope_evidence=excel.scope_evidence if excel.live and wall.checked and wall.ok else (),
        )
        if excel.live and not excel.warnings and wall.ok and wall.checked:
            by_id = {p['id']: p for p in items}
            remaining = []
            for notice in notices:
                post = by_id.get(notice['post_id'])
                if (post and notice['url'] not in outcomes
                        and already_reflected(post, entries, periods, context)
                        and already_reflected(post, result, periods, context)):
                    outcomes[notice['url']] = 'confirmed'
                else:
                    remaining.append(notice)
            notices = remaining
        return result, notices, links, changes, outcomes

    processed, notices, applied, change_history, outcomes = replay(wall.relevant)
    history, revision_warnings = guard_rejected_revisions(known, history, prior_links, applied, periods, context=context)
    if revision_warnings:
        warnings.extend(revision_warnings)
        vk_ok = False
        pending_history = {'group': context.group, 'items': history}
        processed, notices, applied, change_history, outcomes = replay(active_posts(history, periods, context=context))
    # If an unavailable previously applied bulletin cannot be replayed safely,
    # do not silently publish a reverted timetable or advance either source cache.
    lost = retained_links(history, periods, context=context) - set(applied)
    if lost:
        if switching or not old.get('entries') or not lost.issubset(set(prior_links)):
            raise RuntimeError('Невозможно безопасно восстановить ранее применённые изменения VK')
        message = 'Сохранено предыдущее расписание: не удалось повторно применить ' + ', '.join(sorted(lost))
        fallback = {
            **old,
            'source_live': False,
            'vk_ok': False,
            'warnings': list(dict.fromkeys([message] + warnings + old.get('warnings', []))),
            'errors': list(dict.fromkeys(errors + old.get('errors', []))),
        }
        fallback['diagnostics'] = diagnostics(fallback, clock())
        validate_group(fallback['entries'], periods, context)
        LOG.warning('%s', message)
        return [('schedule', fallback)]
    processed = validate_group(processed, periods, context)
    # Preserve the daily legacy version stamp, while publishing exact source check times.
    now = clock()
    day = now.date().isoformat()
    stamp = old.get('updated_at') or now.isoformat()
    if not stamp.startswith(day):
        stamp = now.isoformat()
    payload = {
        'schema_version': 1,
        'group': context.group,
        'updated_at': stamp,
        **check_times({} if switching else old, now, excel.live, vk_ok),
        'source': source,
        'vk': VK,
        'semester_start': periods[0][0].isoformat(),
        'semester_end': periods[-1][1].isoformat(),
        'periods': config['periods'],
        'status': 'ok' if entries else 'unavailable',
        'source_ok': bool(entries),
        'source_live': excel.live,
        'vk_ok': vk_ok,
        'entries': processed,
        'notices': notices,
        'applied_change_links': sorted(set(applied)),
        'change_history': change_history,
        'change_registry': build_registry(history, periods, applied, notices, change_history, outcomes, context=context),
        'vk_retry_queue': retry_queue(
            queue_before,
            queue_inputs(history, periods, context=context),
            notices,
            entries,
            now,
            verified=excel.live and wall.checked,
            registry=old.get('change_registry', []),
            prior_posts=known,
            neighbor=excel.neighbor,
            context=context,
        ),
        'warnings': warnings,
        'errors': errors,
    }
    payload['diagnostics'] = diagnostics(payload, now)
    # Never overwrite a published snapshot with an empty candidate.
    if not entries:
        if context.group == GROUP:
            raise SystemExit('Не найдено безопасного расписания ИОЗ-231')
        raise RuntimeError('Не найдено безопасного расписания '+context.group)
    # Do not advance source snapshots until the entire candidate passed validation.
    snapshots = []
    if excel.pending is not None:
        snapshots.append(('base', excel.pending))
    if pending_history is not None and pending_history != posts_history:
        snapshots.append(('posts', pending_history))
    if should_publish(old, payload, now, force=force):
        snapshots.append(('schedule', payload))
    else:
        LOG.info('Unchanged schedule; timestamp-only publication deferred until 15-minute heartbeat')
    LOG.info('Source check completed at %s: Excel=%s VK=%s', now.isoformat(), excel.live, vk_ok)
    LOG.info(
        'Loaded %d %s lessons, %d applied changes, %d review notices',
        len(entries),
        context.group,
        len(applied),
        len(notices),
    )
    return snapshots
