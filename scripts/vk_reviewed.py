"""Reviewed exception for a split bulletin predating the ИОЗ-232 Git history."""
from hashlib import sha256

from scripts.validation import validate_entries
from scripts.vk_source import OWNER, post_url
from scripts.vk_language import date_values


def reviewed_transfer(entries, post, periods, notes, posts, context):
    if (context.group != 'ИОЗ-232' or post.get('owner_id') != OWNER or post.get('id') != 20514
            or post.get('date') != 1796810823 or post.get('state', 'active') != 'active'
            or any(post.get(k) for k in ('edited', 'is_deleted', 'copy_history', 'attachments'))
            or sha256(post['text'].encode()).hexdigest() !=
            '56488b7b8da750e35a326cd36da62abe715fb1749db12666b4b252a82aeb2749'):
        return None
    source, dest = '2026-12-29', '2026-12-22'
    if (context.pairs.get(7) != ('18:40', '20:00') or context.pairs.get(8) != ('20:10', '21:30')
            or any(e['date'] == source for e in entries)):
        return None
    for later in posts:
        if later['id'] == post['id'] or max(later['date'], later.get('edited') or 0) <= post['date']:
            continue
        if context.mentions(later['text']) and (
                {source, dest}.intersection(date_values(later['text'], later['date']))
                or any(name in later['text'].lower() for name in ('челноков', 'черненьк'))):
            return None

    teacher = 'Доц. А.Ю. Челнокова'
    subject = 'История отечественной культуры'
    # Two anomalous notes corroborate the split dates, never the room for ИОЗ-232.
    for day, start, end, number, label, title in (
            (dest, '18:40', '20:00', 26, 'ИОЗ-222', 'История отечественной культуру'),
            ('2026-12-24', '17:10', '18:30', 48, 'ИОЗ-221', subject)):
        matches = [r for r in notes if r['date'] == day and r['time'] == start]
        expected = dict(group=label, scope_note=label, source_sheet='4иоз', source_row=number,
                        teacher=teacher, kind='Практика', subject=title, room='3213', end=end)
        if len(matches) != 1 or any(matches[0].get(k) != v for k, v in expected.items()):
            return None
    day_rows = [e for e in entries if e['date'] == dest]
    if {r['id'] for r in day_rows} != {'dc92dccc0fab87', '88c44748030daa', '4455ddd09f19c1'}:
        return None
    companion = next(r for r in day_rows if r['id'] == '4455ddd09f19c1')
    if (any(r['teacher'] != 'Проф. С.В. Черненькая' or r.get('changed') or r.get('cancelled')
            or r.get('parallel_id') or r['source'] != 'base' for r in day_rows)
            or (companion['time'], companion['end'], companion['kind'], companion['subject'], companion['room'])
            != ('20:10', '21:30', 'Практика', 'Логика и теория аргументации', '3210')
            or not any(r['teacher'] == teacher and r['subject'] == subject and r['kind'] == 'Практика'
                       and r['source'] == 'base' for r in entries)):
        return None

    # Original 4иоз D29 and D27 from the pre-announcement workbook, SHA-256
    # 9f0291eb2eaacd78207e6679565321ad00ec3111a228b1ddac42842db87f8e5b.
    original = dict(group=context.group, date=source, weekday=1, time='20:10', end='21:30',
                    subject=subject, kind='Практика', teacher=teacher, room='3509', source='base',
                    source_sheet='4иоз', source_row=29, id='7326aa10d0ca26')
    prior = dict(companion, date=source, time='18:40', end='20:00', room='3506', source_row=27)
    url = post_url(post)
    moved = dict(original, date=dest, time='18:40', end='20:00', room='', source='vk',
                 changed=True, change_url=url, previous_date=source, previous_time='20:10',
                 excel_scope_note='ИОЗ-222')
    second = dict(companion, changed=True, change_url=url, previous_date=source, previous_time='18:40')
    rest = [r for r in entries if r is not companion]
    before = validate_entries([*rest, original, prior], periods, group=context.group)
    after = validate_entries([*rest, moved, second], periods, group=context.group)
    return before, after, {'status': 'applicable'}
