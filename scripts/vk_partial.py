"""Reconcile a conflicting cohort note only with independent VK and Excel evidence."""
from scripts.domain import GROUP
from scripts.group_context import DEFAULT_CONTEXT
from scripts.validation import validate_entries
from scripts.vk_language import parse_post, date_values
from scripts.vk_reconcile import reconcile, target_rows
from scripts.vk_source import OWNER, post_url


def recover_scoped_transfer(entries, post, periods, history, evidence, posts):
    try:
        return _recover(entries, post, periods, history, evidence, posts)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        # Keep the original review if evidence is incomplete or contradictory.
        return None


def _recover(entries, post, periods, history, evidence, posts):
    if (not periods or not history or post.get('owner_id') != OWNER or post.get('state', 'active') != 'active'
            or any(post.get(k) for k in ('is_deleted', 'copy_history', 'attachments'))):
        return None
    parsed = parse_post(post)
    ops = parsed['operations']
    if (parsed['unparsed'] or len(ops) != 4 or any(
            not o.get('explicit_group_transfer') or o['type'] != 'transfer' or o['text_issues']
            or len(o['destination_pairs']) != 1 or o.get('subgroup') for o in ops)):
        return None
    own = [o for o in ops if o['groups'] == [GROUP]]
    peer = [o for o in ops if o['groups'] == ['ИОЗ-232']]
    if len(own) != 2 or len(peer) != 2 or len({o['source_date'] for o in ops}) != 1:
        return None
    source = own[0]['source_date']
    dest = own[0]['destination_date']
    if own[1]['destination_date'] != dest or dest == source:
        return None
    def slot(op):
        return DEFAULT_CONTEXT.slots[op['destination_pairs'][0]]
    def at(rows, op):
        return [r for r in rows if r['date'] == op['destination_date'] and r['time'] == slot(op)]
    missing, = [o for o in own if not at(entries, o)]
    sibling, = [o for o in own if o != missing]
    paired, = [o for o in peer if o['teachers'] == missing['teachers']]
    # The same teacher has two explicitly different dates and slots. Both
    # notes in the primary sheet must have the same anomalous cohort prefix.
    row, = at(evidence, missing)
    other, = at(evidence, paired)
    if (row['scope_note'][-1] != GROUP[-1] or other['scope_note'] != row['scope_note'][:-1] + '2'
            or row['teacher'] != other['teacher'] or row['date'] == other['date']
            or row['scope_note'][:-1] == GROUP[:-1] or row['group'] != row['scope_note']
            or other['group'] != other['scope_note'] or row['source_sheet'] != '4иоз'):
        return None
    stamp = max(post['date'], post.get('edited') or 0)
    for later in posts:
        if later['id'] == post['id'] or max(later['date'], later.get('edited') or 0) <= stamp:
            continue
        if DEFAULT_CONTEXT.mentions(later['text']) and (
                {source, dest}.intersection(date_values(later['text'], later['date']))
                or missing['teachers'][0].casefold() in later['text'].casefold()):
            return None

    # Find the latest full, post-announcement workbook. Never revive a
    # deleted class from the archive alone. The raw live cell must match it.
    i = max(i for i, (ts, rows) in enumerate(history) if ts >= stamp and at(rows, missing))
    earlier = history[i][1]
    prior, = at(earlier, missing)
    companion, = at(earlier, sibling)
    if (dict(row, group=GROUP) != dict(prior, scope_note=row['scope_note'])
            or prior.get('parallel_id') or prior.get('cancelled') or prior.get('changed')
            or prior.get('source') != 'base' or not prior.get('room')):
        return None
    for rows in [*(snapshot for _, snapshot in history[i+1:]), entries]:
        if (at(rows, missing) or at(rows, sibling) != [companion]
                or any(r['id'] == prior['id'] for r in rows)
                or target_rows(rows, missing, source, []) or target_rows(rows, missing, dest, [])):
            return None
        # A newly scheduled equivalent elsewhere could be a later move.
        if any(r['teacher'] == prior['teacher'] and r not in earlier for r in rows):
            return None
    proven, report = reconcile(earlier, post, periods, excel_history=history[:i+1])
    url = post_url(post)
    if report['status'] != 'applicable' or not all(
            any(r['id'] == item['id'] and r.get('change_url') == url
                and r.get('previous_date') == source for r in proven) for item in (prior, companion)):
        return None
    # Reuse the exact historical identity, never add foreign group data.
    originals = validate_entries([*entries, dict(prior)], periods)
    result, report = reconcile(originals, post, periods, previous_schedule=proven)
    if report['status'] != 'applicable':
        return None
    restored, = [r for r in result if r['id'] == prior['id']]
    if restored.get('change_url') != url or restored.get('previous_date') != source:
        return None
    restored['source'] = 'vk'
    restored['excel_scope_note'] = row['scope_note']
    return originals, validate_entries(result, periods), report
