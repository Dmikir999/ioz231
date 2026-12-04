"""Replay VK announcements through the publication adapter and compare labeled outcomes."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from scripts import domain
from scripts.validation import validate_entries
from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_source import active_posts


EFFECT_FIELDS = ('teacher', 'subject', 'kind', 'date', 'time', 'room', 'cancelled',
                 'previous_date', 'previous_time', 'previous_room')


def effect_counts(effects):
    return Counter(tuple(sorted(effect.items())) for effect in effects)


def evaluate(entries, posts, periods=None, *, previous_base=(), previous_schedule=(),
             excel_history=None, expected=None):
    latest = {}
    for post in posts:
        key = post.get('owner_id'), post['id']
        if key not in latest or post.get('edited', 0) >= latest[key].get('edited', 0):
            latest[key] = post
    eligible = active_posts(latest.values(), periods) if periods else latest.values()
    journal, outcomes = [], {}
    history_options = {'excel_history': excel_history} if excel_history is not None else {}
    schedule, notices, applied = apply_verified_changes(
        entries, eligible, periods, previous_base=previous_base,
        previous_schedule=previous_schedule, journal=journal, outcomes=outcomes, **history_options,
    )
    if periods:
        validate_entries(schedule, periods)
    applied = set(applied)
    notices_by_url = {notice['url']: notice['reason'] for notice in notices}
    groups = {row['id']: row['group'] for row in schedule}
    effects_by_url = defaultdict(list)
    for event in journal:
        effect = {field: event['after'].get(field) for field in EFFECT_FIELDS}
        if event['after'].get('previous_teacher'):
            effect['previous_teacher'] = event['after']['previous_teacher']
        effect['group'] = groups[event['lesson_id']]
        effects_by_url[event['url']].append(effect)

    rows = []
    fixture_ids = set(expected) if expected is not None else None
    for post in sorted(latest.values(), key=lambda post: (post['date'], post['id'])):
        post_id = str(post['id'])
        if fixture_ids is None:
            if not domain._target(post.get('text', '')):
                continue
        elif post_id not in fixture_ids:
            continue
        url = f"https://vk.com/wall{post.get('owner_id', '')}_{post['id']}"
        status = 'applicable' if url in applied else 'review' if url in notices_by_url else outcomes.get(url, 'missed')
        actual = effects_by_url[url]
        row = {'id': post['id'], 'status': status, 'parser_review': parse_post(post)['requires_review'],
               'changes': actual}
        if url in notices_by_url:
            row['reason'] = notices_by_url[url]
        if expected is not None:
            target = expected[post_id]
            if status == 'applicable':
                if target is None:
                    row['verification'] = 'unverified_automatic'
                elif effect_counts(actual) == effect_counts(target):
                    row['verification'] = 'correct_automatic'
                else:
                    row['verification'] = 'incorrect_automatic'
                    row['expected_changes'] = target
            else:
                row['verification'] = status
        rows.append(row)

    total = len(rows)
    if fixture_ids is not None and (total != len(fixture_ids) or {str(row['id']) for row in rows} != fixture_ids):
        raise ValueError('Expected outcomes must match unique publications in the replay input')
    counts = Counter(row['status'] for row in rows)
    report = {'total': total, 'counts': dict(counts), 'rows': rows,
              'automatic_rate': counts['applicable'] / total if total else None,
              'review_reasons': dict(Counter(row['reason'] for row in rows if row.get('reason')))}
    if expected is not None:
        verified = Counter(row['verification'] for row in rows)
        unlabeled = sorted(applied - {
            f"https://vk.com/wall{post.get('owner_id', '')}_{post['id']}"
            for post in latest.values() if str(post['id']) in fixture_ids
        })
        report.update(verification=dict(verified),
                      unlabeled_automatic=unlabeled,
                      verified_automatic_rate=verified['correct_automatic'] / total if total else None)
    return report


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def excel_versions(base, paths):
    versions = []
    end = datetime.fromisoformat(base['imported_at'])
    if end.tzinfo is None:
        raise ValueError('Excel snapshot has no timezone')
    for snapshot in [*(read(path) for path in paths), base]:
        if snapshot.get('group') != base['group'] or snapshot.get('semester') != base['semester']:
            continue
        stamp = datetime.fromisoformat(snapshot['imported_at'])
        if stamp.tzinfo is None:
            raise ValueError('Excel snapshot has no timezone')
        if stamp <= end:
            versions.append((stamp.timestamp(), snapshot['entries']))
    return versions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('entries', type=Path)
    parser.add_argument('posts', type=Path)
    parser.add_argument('--expected', type=Path)
    parser.add_argument('--previous-schedule', type=Path)
    parser.add_argument('--history', type=Path, nargs='*', default=[])
    parser.add_argument('--use-excel-history', action='store_true')
    parser.add_argument('--repository-history', type=Path,
                        help='Read the same Git-backed Excel evidence as the production updater')
    parser.add_argument('--require-over-92', action='store_true',
                        help='Require correct complete applications on strictly more than 92%% of labeled posts')
    args = parser.parse_args()
    if args.require_over_92 and not args.expected:
        parser.error('--require-over-92 requires --expected')
    if args.repository_history and (args.use_excel_history or args.history):
        parser.error('Choose one source of Excel history')
    base = read(args.entries)
    posts = read(args.posts)
    periods = [tuple(map(date.fromisoformat, pair)) for pair in base['semester']['periods']]
    previous_schedule = read(args.previous_schedule)['entries'] if args.previous_schedule else ()
    if args.repository_history:
        from scripts.vk_excel_history import load_excel_history
        timeline = load_excel_history(args.repository_history, base, periods)
    else:
        timeline = excel_versions(base, args.history) if args.use_excel_history else None
    report = evaluate(
        base['entries'], posts['items'], periods, previous_base=base['entries'],
        previous_schedule=previous_schedule,
        excel_history=timeline,
        expected=read(args.expected) if args.expected else None,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    verification = report.get('verification', {})
    if (verification.get('incorrect_automatic') or verification.get('unverified_automatic')
            or report.get('unlabeled_automatic')):
        raise SystemExit('VK replay applied an incorrect or unverified change')
    if args.require_over_92 and verification.get('correct_automatic', 0)*100 <= 92*report['total']:
        raise SystemExit('Доля полностью верных автоматических замен должна превышать 92%')


if __name__ == '__main__':
    main()
