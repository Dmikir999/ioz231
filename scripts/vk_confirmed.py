"""Verify final state of a compound bulletin without inferring any lesson move."""
from datetime import date

from scripts.vk_language import parse_post
from scripts.vk_reconcile import target_rows, slots, lesson_identity
from scripts.vk_source import OWNER


def already_reflected(post, entries, periods, context):
    if (post.get('owner_id') != OWNER or post.get('state', 'active') != 'active'
            or any(post.get(k) for k in ('attachments', 'copy_history', 'is_deleted'))):
        return False
    try:
        parsed = parse_post(post)
        ops = parsed['operations']
        if parsed['unparsed'] or {o['type'] for o in ops} != {'transfer', 'cancel'}:
            return False
        covered = set()
        for op in ops:
            if (op['groups'] != [context.group] or op.get('subgroup') or len(op['teachers']) != 1
                    or op['source_dates'] != [op['source_date']] or op['source_times']
                    or op.get('all_day') or op.get('compensatory') or op['text_issues']
                    or set(op['flags']) - {'Исходный номер пары не указан'}):
                return False
            for day in op['source_dates'] + op['destination_dates']:
                if not any(a <= date.fromisoformat(day) <= b for a,b in periods):
                    return False
            # This also requires a unique teacher identity in the workbook.
            if target_rows(entries, op, op['source_date'], [], context=context):
                return False
            if op['type'] == 'cancel':
                if op['destination_dates'] or op['rooms']:
                    return False
                continue
            day = op['destination_date']
            if (op['destination_dates'] != [day] or len(op['rooms']) != 1
                    or not op['destination_pairs'] or op['destination_times']):
                return False
            times = slots(op, 'destination', context=context)
            if op['source_pairs'] and len(op['source_pairs']) != len(times):
                return False
            matched = target_rows(entries, op, day, times, context=context)
            if len({lesson_identity(r) for r in matched}) != 1:
                return False
            for t in times:
                row, = [e for e in entries if e['date'] == day and e['time'] == t]
                if (row not in matched or row['id'] in covered or row.get('parallel_id')
                        or row.get('source') != 'base' or row.get('changed') or row.get('cancelled')
                        or row['room'] != op['rooms'][0] or row['end'] != context.ends[t]):
                    return False
                covered.add(row['id'])
        return bool(covered)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return False
