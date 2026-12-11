"""Replay VK announcements through the publication adapter and compare labeled outcomes."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from scripts import domain
# The CI comparator copies this evaluator into the pre-multigroup baseline.
# Keep the metric itself identical; only adapt the legacy call signatures.
try:
    from scripts.group_context import DEFAULT_CONTEXT, GroupContext, GROUP_SPECS
except ModuleNotFoundError as exc:
    if exc.name != 'scripts.group_context':
        raise
    DEFAULT_CONTEXT = None
    GroupContext = None
    GROUP_SPECS = {}
from scripts.validation import validate_entries
from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_source import active_posts


EFFECT_FIELDS = ('teacher', 'subject', 'kind', 'date', 'time', 'room', 'cancelled',
                 'previous_date', 'previous_time', 'previous_room')


def effect_counts(effects):
    return Counter(tuple(sorted(effect.items())) for effect in effects)


def exact_quality(rows, expected, unlabeled_automatic=()):
    """Score full post application separately from exact individual effects.

    A nonempty label is a verified positive, [] is a verified no-change
    case, and None is unknown. Unknowns are visible but never earn credit.
    An application with missing, extra or wrong effects is not a success.
    """
    counts = Counter()
    details = []
    seen = set()
    for row in rows:
        key = str(row['id'])
        if key in seen or key not in expected:
            raise ValueError('Unexpected or duplicate evaluated publication: ' + key)
        seen.add(key)
        target = expected[key]
        changes = row['changes']
        if not isinstance(changes, list) or (target is not None and not isinstance(target, list)):
            raise ValueError('Expected lists of effects or null labels')
        automatic = row['status'] == 'applicable' or bool(changes)
        counts['automatic_posts'] += int(automatic)
        if target is None:
            counts['unknown_posts'] += 1
            counts['unknown_automatic_posts'] += int(automatic)
            if automatic:
                details.append({'id': row['id'], 'issue': 'unverified_automatic'})
            continue
        wanted, got = effect_counts(target), effect_counts(changes)
        matched = sum((wanted & got).values())
        missing = sum((wanted - got).values())
        extra = sum((got - wanted).values())
        counts.update(expected_effects=len(target), actual_known_effects=len(changes),
                      exact_effects=matched, missing_effects=missing, extra_effects=extra)
        if not target:
            counts['negative_posts'] += 1
            counts['negative_automatic_posts'] += int(automatic)
            if automatic:
                details.append({'id': row['id'], 'issue': 'false_automatic_on_negative', 'extra': extra})
            continue
        counts['positive_posts'] += 1
        if row['status'] == 'applicable' and not missing and not extra:
            counts['correct_posts'] += 1
        else:
            counts['failed_positive_posts'] += 1
            counts['incorrect_automatic_posts'] += int(automatic)
            details.append({'id': row['id'], 'issue': 'incorrect_automatic' if automatic else 'not_applied',
                            'status': row['status'], 'matched': matched, 'missing': missing, 'extra': extra})
    if seen != set(expected):
        raise ValueError('Missing evaluated publications: ' + ', '.join(sorted(set(expected) - seen)))
    outside = sorted(set(unlabeled_automatic))
    counts['unlabeled_automatic_posts'] = len(outside)
    counts['automatic_posts'] += len(outside)
    keys = ('positive_posts', 'correct_posts', 'failed_positive_posts', 'negative_posts',
            'negative_automatic_posts', 'unknown_posts', 'unknown_automatic_posts',
            'incorrect_automatic_posts', 'unlabeled_automatic_posts', 'automatic_posts',
            'expected_effects', 'actual_known_effects', 'exact_effects', 'missing_effects', 'extra_effects')
    def ratio(numerator, denominator):
        return counts[numerator] / counts[denominator] if counts[denominator] else None
    return {'counts': {key: counts[key] for key in keys},
            'complete_change_coverage': ratio('correct_posts', 'positive_posts'),
            'automatic_post_precision': ratio('correct_posts', 'automatic_posts'),
            'known_effect_recall': ratio('exact_effects', 'expected_effects'),
            'known_effect_precision': ratio('exact_effects', 'actual_known_effects'),
            'label_coverage': (counts['positive_posts'] + counts['negative_posts']) / len(rows) if rows else None,
            'unlabeled_automatic': outside, 'failures': details}



def goal_status(quality, *, min_positive=30):
    """Strict acceptance gate; labels must be independently sourced."""
    if type(min_positive) is not int or min_positive < 1:
        raise ValueError('Positive sample minimum must be a positive integer')
    counts = quality['counts']
    blockers = []
    if counts['positive_posts'] < min_positive:
        blockers.append('insufficient_verified_positive_posts')
    if counts['unknown_posts']:
        blockers.append('unresolved_reference_labels')
    if counts['correct_posts'] * 100 < counts['positive_posts'] * 90:
        blockers.append('coverage_below_90_percent')
    if not counts['automatic_posts'] or counts['correct_posts'] * 100 < counts['automatic_posts'] * 99:
        blockers.append('precision_below_99_percent')
    if any(counts[key] for key in ('negative_automatic_posts', 'unknown_automatic_posts',
                                    'incorrect_automatic_posts', 'unlabeled_automatic_posts')):
        blockers.append('incorrect_or_unverified_automatic_changes')
    return {'passed': not blockers, 'min_positive': min_positive, 'blockers': blockers}


def evaluate(entries, posts, periods=None, *, previous_base=(), previous_schedule=(),
             excel_history=None, expected=None, context=DEFAULT_CONTEXT, neighbor=()):
    latest = {}
    for post in posts:
        key = post.get('owner_id'), post['id']
        if key not in latest or post.get('edited', 0) >= latest[key].get('edited', 0):
            latest[key] = post
    context_options = {'context': context} if context is not None else {}
    if context is None and neighbor:
        raise ValueError('Legacy baseline cannot evaluate peer allocations')
    eligible = active_posts(latest.values(), periods, **context_options) if periods else latest.values()
    journal, outcomes = [], {}
    history_options = {'excel_history': excel_history} if excel_history is not None else {}
    if neighbor:
        history_options['neighbor'] = neighbor
    schedule, notices, applied = apply_verified_changes(
        entries, eligible, periods, previous_base=previous_base,
        previous_schedule=previous_schedule, journal=journal, outcomes=outcomes, **context_options, **history_options,
    )
    if periods:
        validate_entries(schedule, periods, **({'group':context.group} if context is not None else {}))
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
            if not (context.mentions(post.get('text', '')) if context is not None else domain._target(post.get('text', ''))):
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
        report['exact_quality'] = exact_quality(rows, expected, unlabeled)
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
    parser.add_argument('--neighbor', type=Path, help='Independently verified peer Excel snapshot for shared-group allocations')
    parser.add_argument('--history', type=Path, nargs='*', default=[])
    parser.add_argument('--use-excel-history', action='store_true')
    parser.add_argument('--repository-history', type=Path,
                        help='Read the same Git-backed Excel evidence as the production updater')
    parser.add_argument('--require-90', action='store_true', help='Require exact verified coverage and safety gate')
    parser.add_argument('--min-positive', type=int, default=30, help='Minimum verified positive posts for --require-90')
    parser.add_argument('--require-over-92', action='store_true',
                        help='Require correct complete applications on strictly more than 92%% of labeled posts')
    args = parser.parse_args()
    if (args.require_over_92 or args.require_90) and not args.expected:
        parser.error('Acceptance gate requires --expected')
    if args.min_positive < 1:
        parser.error('--min-positive must be positive')
    if args.repository_history and (args.use_excel_history or args.history):
        parser.error('Choose one source of Excel history')
    base = read(args.entries)
    posts = read(args.posts)
    periods = [tuple(map(date.fromisoformat, pair)) for pair in base['semester']['periods']]
    group=base['group']
    if posts.get('group',group) != group:
        parser.error('Different groups in Excel and VK snapshots')
    if group != domain.GROUP and GroupContext is None:
        parser.error('Legacy baseline supports only '+domain.GROUP)
    context=DEFAULT_CONTEXT if group==domain.GROUP else GroupContext(group,{int(n):tuple(v) for n,v in base['pairs'].items()})
    previous=read(args.previous_schedule) if args.previous_schedule else {}
    if previous.get('group',group) != group:
        parser.error('Previous schedule belongs to a different group')
    previous_schedule=previous.get('entries',())
    neighbor=()
    if args.neighbor:
        peer=read(args.neighbor)
        if {peer.get('group'),group} != {'ИОЗ-231','ИОЗ-232'} or peer.get('semester')!=base['semester'] or peer.get('warnings') or peer.get('sha256')!=base.get('sha256'):
            parser.error('Peer must be a verified snapshot of the same workbook and semester')
        neighbor=validate_entries(peer['entries'],periods,group=peer['group'])
    if args.repository_history:
        from scripts.vk_excel_history import load_excel_history
        path='data/base.json' if group==domain.GROUP else 'data/groups/'+GROUP_SPECS[group]['slug']+'/base.json'
        timeline = (load_excel_history(args.repository_history, base, periods, group=group, path=path)
                    if context is not None else load_excel_history(args.repository_history, base, periods))
    else:
        timeline = excel_versions(base, args.history) if args.use_excel_history else None
    report = evaluate(
        base['entries'], posts['items'], periods, previous_base=base['entries'],
        previous_schedule=previous_schedule,
        excel_history=timeline,
        expected=read(args.expected) if args.expected else None,
        context=context, neighbor=neighbor,
    )
    if args.expected:
        report['goal'] = goal_status(report['exact_quality'], min_positive=args.min_positive)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.require_90 and not report['goal']['passed']:
        raise SystemExit('90% goal not verified: ' + ', '.join(report['goal']['blockers']))
    verification = report.get('verification', {})
    if (verification.get('incorrect_automatic') or verification.get('unverified_automatic')
            or report.get('unlabeled_automatic')):
        raise SystemExit('VK replay applied an incorrect or unverified change')
    if args.require_over_92 and verification.get('correct_automatic', 0)*100 <= 92*report['total']:
        raise SystemExit('Доля полностью верных автоматических замен должна превышать 92%')


if __name__ == '__main__':
    main()
