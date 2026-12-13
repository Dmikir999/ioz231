"""Score independently labeled wall originals at the first scheduled import."""
import argparse
from bisect import bisect_left
from collections import Counter
from datetime import datetime
import gzip
from functools import lru_cache
import json
import re
from pathlib import Path
import sys

from scripts.vk_observation import digest, replay

FIELDS = ('group', 'date', 'time', 'end', 'subject', 'teacher', 'kind', 'room', 'cancelled')
USED = {20383, 20384, 20417, 20465}
MINUTE = 60


def state(row):
    return tuple(row.get(key) if key != 'cancelled' else bool(row.get(key)) for key in FIELDS)


def classify(label, schedule):
    ident = label['id']
    entry = next((r for r in schedule['change_registry'] if r['post_id'] == ident), {})
    changes = [e for e in schedule['change_history'] if e['post_id'] == ident]
    status = entry.get('status', 'missed')
    if not label['in_scope']:
        return 'false_positive' if changes or status in ('applied', 'confirmed') else 'control'
    if status not in ('applied', 'confirmed'):
        if changes:
            return 'unverified_automatic'
        return 'review' if status == 'review' else 'missed'
    if entry.get('retained') or entry.get('edited_at', 0) != label.get('edited', 0):
        return 'unverified_automatic'
    days = label.get('days')
    if not days:
        return 'unverified_automatic'
    def comparable(row):
        if 'state_digest' in row:
            return row['state_digest']
        return digest(state(row))
    expected = []
    for day, rows in days.items():
        for row in rows:
            if row.get('date') != day or not set(FIELDS).issubset(row):
                raise ValueError(f'Неполная разметка расписания для поста {ident}')
            expected.append(comparable(row))
    actual = [comparable(r) for r in schedule['entries'] if r['date'] in days]
    # Require exact source and destination days even when another post affected
    # the same calendar. Extra operations or a wrong attribution also fail.
    if any(e[side]['date'] not in days for e in changes for side in ('before', 'after')):
        return 'incorrect_automatic'
    expected_effects = label.get('effects')
    if not isinstance(expected_effects, list):
        return 'unverified_automatic'
    def effect(e):
        return (e['lesson_id'], comparable(dict(e['before'], group='ИОЗ-231')), comparable(dict(e['after'], group='ИОЗ-231')),
                e['after'].get('previous_date'), e['after'].get('previous_time'))
    for e in expected_effects:
        if any(not (set(FIELDS) - {'group'}).issubset(e[side]) for side in ('before', 'after')):
            raise ValueError(f'Неполная разметка изменения для поста {ident}')
    if Counter(map(effect, changes)) != Counter(map(effect, expected_effects)) or Counter(actual) != Counter(expected):
        return 'incorrect_automatic'
    return 'correct_automatic'


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError('Укажите часовой пояс')
    return dt.timestamp()


def first_tick(stamp):
    # update.yml runs at minutes 02, 07, ..., 57.
    return ((stamp - 2 * MINUTE) // (5 * MINUTE) + 1) * (5 * MINUTE) + 2 * MINUTE


def load_record(record):
    if 'path' in record:
        with gzip.open(record['path'], 'rt', encoding='utf-8') as stream:
            return json.load(stream)
    return record


def verified_pages_epoch(run):
    """Use the successful public verification step, never the deploy start."""
    if run.get('run_attempt', 1) != 1:
        return None
    deploy_jobs = [j for j in run.get('jobs', []) if j.get('name') == 'deploy'
                   and j.get('run_id') == run['id'] and j.get('run_attempt', 1) == 1
                   and j.get('conclusion') == 'success']
    if len(deploy_jobs) != 1:
        return None
    checks = [s for s in deploy_jobs[0].get('steps', [])
              if s.get('name') == 'Подтвердить доступность опубликованного расписания'
              and s.get('conclusion') == 'success' and s.get('completed_at')]
    return instant(checks[0]['completed_at']) if len(checks) == 1 else None


def evaluate(manifest, observations, *, run_replay=False):
    start, through = instant(manifest['start']), instant(manifest['through'])
    if through <= start:
        raise ValueError('Пустой интервал проверки')
    labels = sorted(manifest['posts'], key=lambda p: (p['date'], p['id']))
    ids = {p['id'] for p in labels}
    if len(ids) != len(labels) or any(not start <= p['date'] <= through for p in labels):
        raise ValueError('Повторы ID или публикация вне периода')
    observed = [r for r in observations if r['trigger'] == 'schedule' and r.get('attempt', 1) == 1]
    seen = {p['id']: p['date'] for r in observed for p in r['originals']
            if p.get('date') and start <= p['date'] <= through}
    inventory = manifest.get('scheduled_runs')
    if inventory is not None:
        # GitHub records failed jobs even when the importer never emitted an archive.
        # A later successful artifact must never take their place.
        by_run = {r['run_id']: r for r in observed if r.get('run_id')}
        if len(by_run) != len(observed):
            raise ValueError('Каждому архиву требуется уникальный ID запуска GitHub')
        observations = []
        inventory_ids = set()
        for run in inventory:
            if run.get('event', 'schedule') != 'schedule':
                continue
            ident = run['id']
            if ident in inventory_ids:
                raise ValueError('Повтор запуска в перечне GitHub')
            inventory_ids.add(ident)
            # On a rerun GitHub can replace run_started_at. Use original creation
            # time when first-attempt start is no longer available.
            timestamp = run['run_started_at'] if run.get('run_attempt', 1) == 1 else run['created_at']
            observations.append(dict(by_run.get(ident, {}), started_epoch=instant(timestamp),
                                     pages_verified_epoch=None if run_replay else verified_pages_epoch(run)))
        if by_run.keys() - inventory_ids:
            raise ValueError('В перечне GitHub отсутствует запуск, для которого есть архив')
    else:
        observations = observed
    observations = sorted(observations, key=lambda r: r['started_epoch'])
    starts = [r['started_epoch'] for r in observations]
    outcomes = []
    positives = 0
    cutoff = through
    code_versions = set()
    @lru_cache(maxsize=1)
    def first_schedule(index):
        record = load_record(observations[index])
        return replay(record) if run_replay else record['schedule']
    for p in labels:
        if p['id'] in USED:
            raise ValueError('Обучающий пример попал в независимую выборку')
        tick = first_tick(p['date'])
        at = bisect_left(starts, tick)
        check = observations[at] if at < len(starts) else {}
        on_time = bool(check) and starts[at] < tick + 15 * MINUTE
        original = next((r for r in check.get('originals', []) if r['id'] == p['id']
                         and r.get('date') == p['date']), None)
        if original and (original.get('edited') or 0) != p.get('edited', 0):
            version = (original.get('edited') or 0)
            matches = [r for r in p.get('revisions', []) if r['edited'] == version]
            if len(matches) != 1:
                outcomes.append({'id': p['id'], 'outcome': 'unknown_revision', 'edited': version})
                continue
            p = dict(matches[0], id=p['id'], date=p['date'])
        if type(p.get('in_scope')) is not bool:
            outcomes.append({'id': p['id'], 'outcome': 'unknown_scope'})
            continue
        default = 'missed' if p['in_scope'] else 'unobserved_control'
        observed = default
        reason = 'Нет проверенного снимка первого обновления'
        if check.get('schedule') and check.get('wall_checked') and check.get('excel_live'):
            schedule = first_schedule(at)
            if schedule.get('source_live') and schedule.get('vk_ok'):
                # Check that the actual original was available in this run.
                # A missing original cannot prove a successful negative control.
                if original:
                    code_versions.add(check.get('code_tree', ''))
                    observed = classify(p, schedule)
                    row = next((r for r in schedule['change_registry'] if r['post_id'] == p['id']), {})
                    reason = row.get('reason') or ('Пост отсутствует в реестре' if observed == 'missed' else '')
                else:
                    reason = 'Исходная версия публикации отсутствует в архиве этого запуска'
                    # Detect an incorrect mutation even when original evidence is missing.
                    automatic = any(r['post_id'] == p['id'] and r['status'] in ('applied', 'confirmed')
                                    for r in schedule['change_registry'])
                    if automatic or any(e['post_id'] == p['id'] for e in schedule['change_history']):
                        observed = 'unverified_automatic' if p['in_scope'] else 'false_positive'
        outcome = observed if on_time or not p['in_scope'] else 'missed'
        if p['in_scope'] and not on_time:
            reason = 'Плановый импорт пропустил первое 15-минутное окно'
        published = check.get('pages_verified_epoch') if not run_replay else None
        if published is not None and published < starts[at]:
            published = None
        pages_delay = round((published - p['date']) / MINUTE, 1) if published is not None else None
        pages_on_time = (on_time and published < tick + 15 * MINUTE) if published is not None else None
        outcomes.append({'id': p['id'], 'in_scope': p['in_scope'],
                         'pages_verification_delay_minutes': pages_delay, 'pages_verified_in_window': pages_on_time,
                         'outcome': outcome, 'reason': reason, 'first_tick': tick,
                         'first_observed_outcome': observed, 'on_time': on_time,
                         'delay_minutes': round((starts[at] - p['date']) / MINUTE, 1) if check else None})
        positives += int(p['in_scope'])
        if positives == 50:
            cutoff = p['date']
            break
    unclassified = sorted(i for i, t in seen.items() if t <= cutoff and i not in ids)
    counts = Counter(r['outcome'] for r in outcomes)
    reasons = Counter(r['reason'] for r in outcomes if r.get('reason') and r['outcome'] in ('missed', 'review'))
    blocked = (inventory is None or unclassified or manifest.get('source_verified') is not True or not manifest.get('source')
               or counts['unknown_scope'] or counts['unknown_revision'] or counts['unobserved_control']
               or (not run_replay and (len(code_versions) != 1 or '' in code_versions)))
    observed_errors = any(r.get('first_observed_outcome') in
                          ('incorrect_automatic', 'unverified_automatic', 'false_positive') for r in outcomes)
    passed = (not blocked and not observed_errors and positives == 50 and counts['correct_automatic'] >= 46
              and not any(counts[k] for k in ('incorrect_automatic', 'unverified_automatic', 'false_positive')))
    first_correct = sum(r.get('first_observed_outcome') == 'correct_automatic' for r in outcomes)
    pages_observed = sum(r.get('in_scope') is True and r.get('pages_verified_in_window') is not None
                         for r in outcomes)
    pages_correct = sum(r.get('outcome') == 'correct_automatic' and r.get('pages_verified_in_window') is True
                        for r in outcomes)
    return dict(published_evidence_total=pages_observed,
                published_verified_correct_in_window=pages_correct,
                published_verified_rate=pages_correct/positives if positives and pages_observed else None,
                first_observed_correct=first_correct,
                first_observed_rate=first_correct/positives if positives else None, total=positives, correct=counts['correct_automatic'],
                rate=counts['correct_automatic']/positives if positives else None,
                passed=bool(passed), counts=dict(counts), missing_labels=unclassified,
                observed_code_trees=sorted(code_versions), run_inventory_supplied=inventory is not None,
                review_reasons=dict(reasons), rows=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--replay-with', type=Path, help='Checkout containing the frozen importer')
    parser.add_argument('--runs', type=Path, help='JSON array of GitHub scheduled update.yml runs for the period')
    parser.add_argument('--require-pass', action='store_true')
    args = parser.parse_args()
    if args.replay_with:
        sys.path.insert(0, str(args.replay_with.resolve()))
        # scripts is an implicit namespace package; its path follows sys.path.
        if not (args.replay_with / 'scripts/import_plan.py').is_file():
            raise SystemExit('Отсутствует проверяемый обработчик')
    records = []
    for path in args.directory.rglob('*.json.gz'):
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            record = json.load(stream)
        if record.get('schema') == 2 and args.replay_with:
            raise ValueError('Для повтора нужны локальные исходники, публичный отчёт содержит только хеши')
        if record.get('schema') not in (1, 2):
            raise ValueError(f'Неизвестная версия записи {path.name}')
        record['started_epoch'] = instant(record['started'])
        # Keep the whole semester index small. Load full evidence only for scored runs.
        run_id = record.get('run_id')
        if not run_id:
            for part in path.parts:
                if artifact := re.fullmatch(r'vk-observation-(\d+)-(\d+)', part):
                    run_id = int(artifact[1])
                    break
        records.append(dict(path=path, run_id=run_id, trigger=record['trigger'], attempt=record.get('attempt', 1),
                            started_epoch=record['started_epoch'],
                            originals=[{k: p[k] for k in ('id', 'date', 'edited') if k in p} for p in record['originals']],
                            wall_checked=record['wall_checked'], excel_live=record['excel_live'],
                            code_tree=record.get('code_tree', ''), schedule=bool(record.get('schedule'))))
    manifest = json.loads(args.manifest.read_text())
    if args.runs:
        manifest['scheduled_runs'] = json.loads(args.runs.read_text())
    result = evaluate(manifest, records, run_replay=bool(args.replay_with))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.require_pass and not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
