"""Read-only resolution of language operations against a verified group timetable."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
import copy
import re
from datetime import date
from scripts.vk_contract import Operation, OperationReport, PostReport
from scripts import domain as old
from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_language import parse_post, normalize, ROOMS, TEACHER
from scripts.teacher_identity import forms, surname

SLOTS={i:old.PAIR_TIMES[k][0] for i,k in enumerate(('V','VI','VII','VIII'),5)}
ENDS={start:end for start,end in old.PAIR_TIMES.values()}
CONTEXT_FLAGS={'Исходный номер пары не указан',
               'Не указано, является ли занятие новым или перенесённым',
               'Указано только оставшееся занятие; отменяемые пары нужно сверить'}
def slots(op,prefix, *, grid=None, context=DEFAULT_CONTEXT):
    grid = context.slots if grid is None else grid
    nums=op[prefix+'_pairs'];times=op[prefix+'_times']
    if any(n not in grid for n in nums):
        raise ValueError('Номер пары не подтверждён сеткой времени '+context.group)
    mapped=[grid[n] for n in nums]
    if mapped and times and set(mapped)!=set(times):
        raise ValueError('Номер пары и время противоречат друг другу')
    return mapped or times

def normalized_teacher_name(value):
    spelling = ' '.join(value.casefold().replace('ё', 'е').split())
    # Official МГПУ staff profile, corroborated by the full name and subject
    # in the pre-change workbook. Limit correction to these initials.
    if re.fullmatch(r'проф\. с\.\s*в\. чер(?:е)?ненькая', spelling):
        return 'проф. с.в. черненькая'
    return spelling


def subject_forms(value):
    name = value.casefold().strip()
    forms = {name}
    # The complete Excel title is inflected after "по": Английский язык → Английскому языку.
    language = re.fullmatch(r'([а-яё]+ск)ий язык', name)
    if language:
        forms.add(language[1] + 'ому языку')
    return forms


INITIALLED_SURNAME = re.compile(r'(?<![а-яё])((?:[а-яё]\.\s*){1,2})([а-яё]+(?:-[а-яё]+)*)$')


def teacher_matches_initials(raw, candidate):
    wanted = INITIALLED_SURNAME.search(normalized_teacher_name(raw))
    known = INITIALLED_SURNAME.search(normalized_teacher_name(candidate))
    if wanted is None or known is None:
        return False
    wanted_initials = re.sub(r'\W', '', wanted[1])
    known_initials = re.sub(r'\W', '', known[1])
    return known_initials.startswith(wanted_initials) and wanted[2] in forms(known[2])


# The archive also uses surname-first initials in cancellations, e.g.
# “занятий Черных О.Ю. не будет”. The parser preserves this full phrase.
BARE_CANCEL_INITIALS = re.compile(
    r'\b(?:заняти[йея]|лекци[ийя]|пар[ыу]?)\s+(?:у\s+)?'
    r'(?P<name>[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)*)\s+'
    r'(?P<initials>[А-ЯЁ]\.\s*[А-ЯЁ]\.)\s+'
    r'(?:не\s+(?:будет|состо\w*|пройд\w*)|отмен\w*)', re.I)


def explicit_initial_mentions(op, target):
    evidence = []
    for mention in op.get('teacher_evidence', []):
        if surname(mention) == target and INITIALLED_SURNAME.search(normalized_teacher_name(mention)):
            evidence.append(mention)
        elif op['type'] == 'cancel':
            match = BARE_CANCEL_INITIALS.fullmatch(mention)
            if match and surname(match['name']) == target:
                evidence.append(match['initials'] + ' ' + match['name'])
    return evidence


def target_rows(entries,op,day,wanted, *, group=None, context=DEFAULT_CONTEXT):
    group = context.group if group is None else group
    pool=[e for e in entries if e.get('group')==group and not e.get('cancelled') and e['date']==day]
    teacher_names=op['teachers']
    if teacher_names:
        # Disambiguate across the whole group, including cancelled lessons.
        candidates = {e['teacher'] for e in entries if e.get('group') == group and e.get('teacher')}
        identities = set()
        for raw in teacher_names:
            if op.get('teacher_with_initials'):
                names = {normalized_teacher_name(name) for name in candidates
                         if teacher_matches_initials(raw, name)}
            elif ' ' in raw:
                suffix = ' ' + normalized_teacher_name(raw)
                names = {normalized_teacher_name(name) for name in candidates
                         if (' ' + normalized_teacher_name(name)).endswith(suffix)}
            else:
                target = surname(raw)
                # The language parser retains the written rank/initials in
                # teacher_evidence even when teachers contains only surnames.
                # Never discard explicit initials and then select a different
                # person with that surname (even when only one is in Excel).
                evidence = explicit_initial_mentions(op, target)
                names = {normalized_teacher_name(name) for name in candidates
                         if target in forms(normalized_teacher_name(name))
                         and all(teacher_matches_initials(mention, name) for mention in evidence)}
            if len(names) != 1:
                raise ValueError('Преподаватель не найден однозначно в Excel: ' + raw)
            identities.update(names)
        pool=[e for e in pool if normalized_teacher_name(e.get('teacher') or '') in identities]
    if op.get('kind'):
        if op['kind'] == 'exam':
            pool = [row for row in pool if re.fullmatch(r'(?:модульный\s+)?экзамен',
                                                       (row.get('kind') or '').strip(), re.I)]
        else:
            needle = 'лекц' if op['kind'] == 'lecture' else 'практ'
            pool = [row for row in pool if needle in (row.get('kind') or '').casefold()]
    if op.get('subject_evidence'):
        subjects={x.casefold().strip() for x in op['subject_evidence']}
        pool=[e for e in pool if subject_forms(e.get('subject','')) & subjects]
    if wanted:pool=[e for e in pool if e['time'] in wanted]
    if teacher_names and identities-{normalized_teacher_name(e.get('teacher') or '') for e in pool}:return []
    return pool

def lesson_identity(row):
    """Exact academic identity, independent of date, room and row number."""
    return (old._norm(row.get('group')).casefold(),
            normalized_teacher_name(row.get('teacher') or ''),
            *(old._norm(row.get(k)).casefold().replace('ё', 'е') for k in ('subject', 'kind')))


def same_lesson(left,right):
    identity=lesson_identity(left)
    return all(identity) and identity==lesson_identity(right)


def verify_reflected_transfer(done,op,source,destination,a,b,url,previous_base,previous_schedule, *, context=DEFAULT_CONTEXT):
    """A current destination alone cannot prove that an original lesson moved.

    Accept either the same previously published, explicitly attributed record,
    or a unique transition from an earlier Excel snapshot where all original
    lessons existed and all destination slots were empty.
    """
    ordered=sorted(done,key=lambda e:e['time'])
    if len(a)!=len(b) or not a or a!=sorted(set(a)) or b!=sorted(set(b)):
        return False
    if len({lesson_identity(e) for e in ordered})!=1:
        return False
    def published_match(e,t):
        candidates=[p for p in previous_schedule if p.get('id') and p.get('id')==e.get('id')
                    and p.get('change_url')==url and p.get('changed') is True
                    and not p.get('cancelled') and not p.get('parallel_id')
                    and p.get('date')==destination and p.get('time')==e['time']
                    and p.get('previous_date')==source and p.get('previous_time')==t
                    and same_lesson(p,e)]
        return len(candidates)==1
    if all(published_match(e,t) for e,t in zip(ordered,a)):
        return True
    # Excel row IDs may change after a move. Require unique prior attribution
    # by exact academic identity, original slot and destination, not just ID.
    def attributed_match(e,t):
        candidates=[p for p in previous_schedule if p.get('change_url')==url
                    and p.get('changed') is True and not p.get('cancelled')
                    and not p.get('parallel_id') and p.get('date')==destination
                    and p.get('time')==e['time'] and p.get('previous_date')==source
                    and p.get('previous_time')==t and same_lesson(p,e)]
        return len(candidates)==1
    if all(attributed_match(e,t) for e,t in zip(ordered,a)):
        return True
    if not previous_base:
        return False
    old_source=target_rows(previous_base,op,source,a, context=context)
    if len(old_source)!=len(a) or {e['time'] for e in old_source}!=set(a):
        return False
    if any(e.get('parallel_id') for e in old_source):
        return False
    # No independent lesson may have occupied the destination previously.
    if any(p.get('group')==context.group and not p.get('cancelled')
           and p.get('date')==destination and p.get('time') in b
           for p in previous_base):
        return False
    return all(same_lesson(p,e) for p,e in zip(sorted(old_source,key=lambda x:x['time']),ordered))


def verify_excel_transition(done, op, source, destination, a, b, url, timeline, announced_at, *, after_announcement=False, context=DEFAULT_CONTEXT):
    """Find the transition into the Excel state still observed at the destination."""
    if not timeline or not a:
        return False
    newer_stamp = None
    empty_stage = None
    ordered = sorted(done, key=lambda row: row['time'])
    for stamp, rows in reversed(timeline):
        # A later reversion or a disputed destination breaks the evidence chain.
        destination_rows = [row for row in rows if row.get('group') == context.group
                            and not row.get('cancelled') and row['date'] == destination
                            and row['time'] in b]
        destination_rows.sort(key=lambda row: row['time'])
        reflected = len(destination_rows) == len(ordered) and all(
            row['time'] == current['time'] and not row.get('parallel_id')
            and same_lesson(row, current)
            for row, current in zip(destination_rows, ordered)
        )
        if after_announcement and reflected:
            scoped = target_rows(rows, op, destination, [], context=context)
            reflected = len(scoped) == len(destination_rows) and all(row in scoped for row in destination_rows)
        if reflected and not target_rows(rows, op, source, a, context=context):
            newer_stamp = stamp
            continue
        if newer_stamp is None:
            return False
        if op.get('explicit_group_transfer') and not after_announcement and not destination_rows:
            old_slot = [row for row in rows if row.get('group') == context.group and not row.get('cancelled')
                        and row['date'] == source and row['time'] in a]
            if not old_slot and not target_rows(rows, op, source, [], context=context) and not target_rows(rows, op, destination, [], context=context):
                # Consecutive snapshots can record the same empty intermediate
                # state. A conflicting occupant breaks the chain below.
                if not announced_at - 6 * 3600 <= stamp < newer_stamp:
                    return False
                empty_stage = stamp
                continue
        if empty_stage is not None and not announced_at - 6 * 3600 <= stamp < empty_stage <= announced_at <= newer_stamp:
            return False
        # Require adjacent observations close to the announcement. Skipping a
        # contradictory intervening version would confuse repeat lessons with moves.
        day = 24 * 60 * 60
        if after_announcement and not stamp <= announced_at <= newer_stamp:
            return False
        if not announced_at - day <= stamp < newer_stamp <= announced_at + day:
            return False
        return verify_reflected_transfer(done, op, source, destination, a, b, url, rows, (), context=context)
    return False


def reconcile_retained_source(entries, matches, op, destination, times, room, url, timeline,
                              announced_at, previous_schedule, *, context=DEFAULT_CONTEXT):
    """An Excel edit can add the replacement before removing the original row."""
    if (len(matches) != 1 or not op.get('kind') or not room or not times
            or (len(times) > 1 and len(op['groups']) < 2)):
        return False
    original = matches[0]
    source_times = slots(op, 'source', context=context)
    destination_text = re.search(r'\bсо?\s+.+?\s+на\s+(.+)', op['text'], re.I)
    if (not destination_text or not ROOMS.search(destination_text[1])
            or (source_times and source_times != [original['time']])
            or original.get('changed') or original.get('parallel_id') or original['date'] == destination):
        return False
    candidates = target_rows(entries, op, destination, times, context=context)
    if len(candidates) != 1:
        return False
    replacement = candidates[0]
    if (replacement.get('changed') or replacement.get('parallel_id')
            or replacement.get('room') != room or not same_lesson(original, replacement)):
        return False
    def at(rows, day, time):
        return [row for row in rows if row.get('group') == context.group
                and row['date'] == day and row['time'] == time and not row.get('cancelled')]

    def unique_match(rows, reference):
        return (len(rows) == 1 and not rows[0].get('parallel_id')
                and rows[0].get('room') == reference.get('room') and same_lesson(rows[0], reference))

    if not unique_match(at(entries, destination, replacement['time']), replacement):
        return False
    def previously_attributed():
        source = [row for row in previous_schedule if row.get('id') == original.get('id')
                  and row.get('date') == original['date'] and row.get('time') == original['time']
                  and row.get('change_url') == url and row.get('cancelled') is True
                  and row.get('changed') is True]
        target = at(previous_schedule, destination, replacement['time'])
        return (unique_match(source, original) and unique_match(target, replacement)
                and target[0].get('change_url') == url and target[0].get('changed') is True
                and target[0].get('previous_date') == original['date']
                and target[0].get('previous_time') == original['time'])

    def newly_added():
        if announced_at is None:
            return False
        first_present = None
        for stamp, rows in reversed(timeline):
            source = target_rows(rows, op, original['date'], source_times, context=context)
            if not unique_match(source, original) or source[0]['time'] != original['time']:
                return False
            target = at(rows, destination, replacement['time'])
            scoped = target_rows(rows, op, destination, times, context=context)
            if unique_match(target, replacement) and target == scoped:
                first_present = stamp
                continue
            return (not target and not scoped and first_present is not None
                    and announced_at - 86400 <= stamp <= announced_at <= first_present <= announced_at + 86400
                    and stamp < first_present)
        return False

    if not previously_attributed() and not newly_added():
        return False
    original.update(cancelled=True, changed=True, change_url=url)
    replacement.update(previous_date=original['date'], previous_time=original['time'],
                       changed=True, change_url=url)
    return True


def replace_slot_field(entries, op, times, url, previous_base, previous_schedule, *, context=DEFAULT_CONTEXT):
    if op['groups'] != [context.group] or len(times) != 1 or not op['source_date']:
        raise ValueError('Для замены нужны точные группа, дата и одна пара')
    def at_slot(rows):
        return [row for row in rows if row.get('group') == context.group and not row.get('cancelled')
                and row['date'] == op['source_date'] and row['time'] == times[0]]
    matches = at_slot(entries)
    if len(matches) != 1 or matches[0].get('parallel_id'):
        raise ValueError('На указанное время нет одной однозначной пары')
    row = matches[0]
    field = op['field']
    if field=='room' and any(op.get(key) for key in ('teachers','subject_evidence','kind')):
        if row not in target_rows(entries,op,op['source_date'],times, context=context):
            raise ValueError('Указанные преподаватель или дисциплина не совпадают с парой в Excel')
    before, after = op['old_value'], op['new_value']
    if field == 'teacher':
        catalogue = {record.get('teacher', '') for records in (entries, previous_base, previous_schedule)
                     for record in records if record.get('group') == context.group}
        catalogue.update(record['previous_teacher'] for record in at_slot(previous_schedule)
                         if record.get('change_url') == url and record.get('previous_teacher')
                         and record.get('id') == row.get('id') and record.get('changed') is True)
        def identity(raw):
            named = TEACHER.fullmatch(raw)
            if not named:
                raise ValueError('Не указана фамилия преподавателя')
            def title_and_initials(text, match):
                prefix = re.sub(r'\s+', '', text[:match.start(1)].casefold())
                return re.sub(r'^ст\.преп\.', 'ст.пр.', prefix)
            prefix = title_and_initials(raw, named)
            people = set()
            for teacher in catalogue:
                known = TEACHER.fullmatch(teacher or '')
                if (known and surname(named[1]) in forms(teacher)
                        and title_and_initials(teacher, known).startswith(prefix)):
                    people.add(teacher)
            if len(people) != 1:
                raise ValueError('Преподаватель не подтверждён однозначно в расписании')
            return people.pop()
        before, after = identity(before), identity(after)
    if op.get('replacement_room'):
        courses = {(r['subject'], r['kind']) for r in entries
                   if r.get('group') == context.group and r.get('teacher') == after and not r.get('cancelled')
                   and not r.get('changed')}
        if not row.get('subject') or not row.get('kind') or courses != {(row['subject'], row['kind'])}:
            raise ValueError('Дисциплина и вид занятия нового преподавателя не подтверждены однозначно')
        # A reflected teacher change alone is insufficient to attribute the new room.
        if row.get(field) != before:
            raise ValueError('Исходный преподаватель совместной замены не подтверждён')
    if before == after:
        raise ValueError('Исходное и новое значения совпадают')
    previous_key = 'previous_' + field
    if row.get(field) != before:
        def corroborates(rows, published):
            candidates = at_slot(rows)
            if len(candidates) != 1:
                return False
            prior = candidates[0]
            unchanged = ('id', 'subject', 'kind', 'teacher' if field == 'room' else 'room')
            if prior.get('parallel_id') or any(prior.get(key) != row.get(key) for key in unchanged):
                return False
            if published:
                return (prior.get('changed') is True and prior.get('change_url') == url
                        and prior.get(field) == after and prior.get(previous_key) == before)
            return prior.get(field) == before
        if row.get(field) != after or not (corroborates(previous_base, False) or corroborates(previous_schedule, True)):
            raise ValueError('Исходное значение замены не совпадает с расписанием')
    if op.get('replacement_room') and row.get('room') != op['replacement_room']:
        row.update(previous_room=row.get('room'), room=op['replacement_room'])
    row.update({field: after, previous_key: before, 'changed': True, 'change_url': url})
    return 1, 'Замена подтверждена для указанной пары'


def confirm_scheduled_lesson(entries, op, destination, times, room, url, *, context=DEFAULT_CONTEXT):
    if not times or not destination or not op['teachers']:
        raise ValueError('Нельзя однозначно подтвердить занятие')
    matches = target_rows(entries, op, destination, times, context=context)
    if (
        not matches
        or len(matches) != len(times)
        or {e['time'] for e in matches} != set(times)
        or any(e.get('parallel_id') for e in matches)
    ):
        raise ValueError('Заявленное занятие не найдено однозначно в Excel')
    changes = [e for e in matches if room and (e.get('room') or '') != room]
    for e in changes:
        old._set_room(e, room)
        e['change_url'] = url
    return (
        len(changes),
        'Аудитория уточнена для подтверждённой пары'
        if changes
        else 'Объявление совпадает с Excel; фактического изменения нет',
    )


@dataclass(frozen=True)
class TransferEvidence:
    previous_base: list | tuple
    previous_schedule: list | tuple
    timeline: list | tuple
    announced_at: int | float | None
    neighbor: list | tuple = ()


def inferred_source_times(op, rows, expected_count, *, context=DEFAULT_CONTEXT):
    historic = target_rows(rows, op, op['source_date'], [], context=context)
    times = sorted({row['time'] for row in historic})
    if (len(times) == len(historic) == expected_count and all(t in context.ends for t in times)
            and len({lesson_identity(row) for row in historic}) == 1
            and not any(row.get('parallel_id') for row in historic)):
        return times
    return []


def prior_transfer_times(op, destination_times, evidence, url, *, context=DEFAULT_CONTEXT):
    if evidence.previous_base:
        times = inferred_source_times(op, evidence.previous_base, len(destination_times), context=context)
        if times:
            return times
    # The source can already be gone from the last import. Search back only
    # to the first observed source and verify the full transition below.
    for stamp, rows in reversed(evidence.timeline):
        if evidence.announced_at is None or stamp < evidence.announced_at - 86400:
            break
        if target_rows(rows, op, op['source_date'], [], context=context):
            return inferred_source_times(op, rows, len(destination_times), context=context)
    prior = sorted((r for r in evidence.previous_schedule
                    if r.get('change_url') == url and r.get('changed') and not r.get('cancelled')
                    and r.get('group') == context.group and r.get('previous_date') == op['source_date']
                    and r.get('date') == op['destination_date'] and r.get('time') in destination_times),
                   key=lambda r: r['time'])
    if [r['time'] for r in prior] == destination_times:
        times = [r.get('previous_time') for r in prior]
        if all(t in context.ends for t in times) and times == sorted(set(times)):
            return times
    return []


def late_calendar_snapshot(timeline, announced_at):
    """The first verified observation is after the bulletin, not a pre-change baseline."""
    if not timeline or announced_at is None:
        return None
    stamps = [stamp for stamp, _ in timeline]
    if stamps != sorted(set(stamps)) or stamps[0] <= announced_at:
        return None
    return timeline[-1][1]


def verify_late_calendar_transfer(entries, op, matches, destination_times, room, url, evidence, *, context=DEFAULT_CONTEXT):
    """Verify calendar facts without claiming a historically proven row identity.

    An explicit transfer says that the original class must not take place at
    the old date. If the matching destination is already present, preserve
    its identity. A retained source is cancelled only with independent
    scope corroboration from another group's current verified workbook rows.
    """
    snapshot = late_calendar_snapshot(evidence.timeline, evidence.announced_at)
    source, destination = op['source_date'], op['destination_date']
    if (snapshot is None or not source or not destination or source == destination
            or not destination_times or len(op['teachers']) != 1
            or op.get('subgroup') or op.get('compensatory')
            or len(op.get('source_dates', [])) != 1 or len(op.get('destination_dates', [])) != 1):
        return None
    if len(op['groups']) > 1 and len(destination_times) > 1:
        return None
    if len(op['groups']) > 1 and not op.get('kind'):
        return None
    done = sorted(target_rows(entries, op, destination, destination_times, context=context),
                  key=lambda row: row['time'])
    observed = sorted(target_rows(snapshot, op, destination, destination_times, context=context),
                      key=lambda row: row['time'])
    if ([row['time'] for row in done] != destination_times or done != observed
            or len({lesson_identity(row) for row in done}) != 1
            or any(row.get('parallel_id') or row.get('changed') or
                   row.get('end') != context.ends.get(row['time']) or
                   (room and row.get('room') != room) for row in done)):
        return None
    if any(row not in done and row.get('group') == context.group
           and row['date'] == destination and row['time'] in destination_times
           and not row.get('cancelled') for row in entries):
        return None
    before = slots(op, 'source', context=context)
    observed_source = target_rows(snapshot, op, source, before, context=context)
    if sorted(matches, key=lambda row: row['id']) != sorted(observed_source, key=lambda row: row['id']):
        return None
    if matches:
        # The bulletin explicitly removes the original occurrence. A late
        # same-group snapshot alone is insufficient; corroborate the shared
        # announcement against the other named group's actual timetable.
        if (len(matches) != 1 or len(done) != 1 or not room
                or op.get('kind') not in ('lecture', 'practice')
                or len(op['groups']) < 2 or not evidence.neighbor):
            return None
        original, replacement = matches[0], done[0]
        if (original.get('changed') or original.get('parallel_id') or original.get('subgroup')
                or original.get('end') != context.ends.get(original['time'])
                or not same_lesson(original, replacement)):
            return None
        peer_groups = {row.get('group') for row in evidence.neighbor}
        if len(peer_groups) != 1:
            return None
        peer = next(iter(peer_groups))
        if peer == context.group or peer not in op['groups']:
            return None
        peer_old = target_rows(evidence.neighbor, op, source, before, group=peer, context=context)
        peer_new = target_rows(evidence.neighbor, op, destination, [], group=peer, context=context)
        if len(peer_old) != 1 or len(peer_new) != 1:
            return None
        pold, pnew = peer_old[0], peer_new[0]
        if (any(row.get('changed') or row.get('parallel_id') or row.get('subgroup')
                or row.get('end') != context.ends.get(row['time']) for row in (pold,pnew))
                or lesson_identity(pold)[1:] != lesson_identity(original)[1:]
                or lesson_identity(pnew)[1:] != lesson_identity(replacement)[1:]
                or pnew.get('room') != room):
            return None
        if op['kind'] == 'lecture':
            if (pold['time'],pnew['time']) != (original['time'],replacement['time']):
                return None
        elif (not op.get('allocation_detail') or pold['time'] == original['time']
              or pnew['time'] == replacement['time']):
            return None
        if any(row not in (pold,pnew) and not row.get('cancelled')
               and ((row['date'],row['time']) in ((pold['date'],pold['time']),
                                                    (pnew['date'],pnew['time'])))
               for row in evidence.neighbor):
            return None
        # No claim that the destination row originated from this source row.
        # Only the uniquely scoped original occurrence is explicitly cancelled.
        original.update(cancelled=True, changed=True, change_url=url)
        return 1, 'Исходная пара снята по общему объявлению; новая подтверждена расписаниями групп'
    # Verify only the calendar state, not the historical row identity.
    return 0, 'Календарь соответствует переносу; история исходной пары не установлена'


def apply_transfer(entries, op, matches, source_times, destination_times, room, url, evidence, *, context=DEFAULT_CONTEXT):
    source, destination = op['source_date'], op['destination_date']
    if not destination_times or not destination:
        raise ValueError('Не указано новое время')
    if len(op['teachers']) > 1:
        raise ValueError('Несколько преподавателей в переносе')
    if matches and len({(e['subject'], e.get('kind')) for e in matches}) > 1:
        raise ValueError('Несколько дисциплин или типов занятия в переносе')
    if not matches:
        # Already reflected, only if the previous slots were explicitly named.
        # Infer omitted original slots only from a verified historical Excel
        # snapshot, never from the destination alone.
        if not source_times and op['teachers']:
            source_times = prior_transfer_times(op, destination_times, evidence, url, context=context)
        if not source_times or len(source_times) != len(destination_times) or not op['teachers']:
            verified = verify_late_calendar_transfer(entries, op, matches, destination_times, room, url, evidence, context=context)
            if verified is not None:
                return verified
            raise ValueError('Исходное занятие не найдено')
        done = target_rows(entries, op, destination, destination_times, context=context)
        if (
            len(done) != len(destination_times)
            or {e['time'] for e in done} != set(destination_times)
            or any(e.get('parallel_id') for e in done)
        ):
            raise ValueError('Перенос не подтверждён в Excel')
        if any(
            e not in done
            and not e.get('cancelled')
            and e['date'] == destination
            and e['time'] in destination_times
            for e in entries
        ):
            raise ValueError('Конфликт в новом времени')
        confirmed = verify_reflected_transfer(
            done,
            op,
            source,
            destination,
            source_times,
            destination_times,
            url,
            evidence.previous_base,
            evidence.previous_schedule,
            context=context)
        if not confirmed and evidence.announced_at is not None:
            confirmed = verify_excel_transition(
                done,
                op,
                source,
                destination,
                source_times,
                destination_times,
                url,
                evidence.timeline,
                evidence.announced_at,
            context=context)
        if not confirmed:
            verified = verify_late_calendar_transfer(entries, op, matches, destination_times, room, url, evidence, context=context)
            if verified is not None:
                return verified
            raise ValueError(
                'Занятие на новой дате найдено, но его связь с исходной парой не подтверждена историей Excel или календаря'
            )
        for e, t in zip(sorted(done, key=lambda x: x['time']), source_times):
            if room:
                old._set_room(e, room)
            e.update(previous_date=source, previous_time=t, changed=True, change_url=url)
        return len(done), 'Перенос уже отражён в Excel'
    if reconcile_retained_source(
        entries,
        matches,
        op,
        destination,
        destination_times,
        room,
        url,
        evidence.timeline,
        evidence.announced_at,
        evidence.previous_schedule,
            context=context):
        return 2, 'Появление новой пары подтверждено историей Excel; исходная снята по объявлению'
    verified = verify_late_calendar_transfer(entries, op, matches, destination_times, room, url, evidence, context=context)
    if verified is not None:
        return verified
    if (
        len(matches) != len(destination_times)
        or len({e['time'] for e in matches}) != len(matches)
        or (source_times and {e['time'] for e in matches} != set(source_times))
    ):
        raise ValueError(
            f'Число или состав исходных пар неоднозначны: найдено {len(matches)}, указано новых {len(destination_times)}'
            + (
                '; общий диапазон для нескольких групп не определяет пару ИОЗ-231'
                if len(op['groups']) > 1
                else ''
            )
        )
    if any(e.get('parallel_id') for e in matches):
        raise ValueError('Параллельные занятия требуют проверки')
    matches.sort(key=lambda x: x['time'])
    for e, t in zip(matches, destination_times):
        occupied = [
            other
            for other in entries
            if other not in matches
            and not other.get('cancelled')
            and other['date'] == destination
            and other['time'] == t
        ]
        if occupied:
            if any(
                all(other.get(k) == e.get(k) for k in ('teacher', 'subject', 'kind')) for other in occupied
            ):
                raise ValueError(
                    'Совпадающее занятие уже есть в Excel на новой дате; не подтверждено, что это та же пара'
                )
            raise ValueError('Конфликт в новом времени')
    for e, t in zip(matches, destination_times):
        e.update(
            previous_date=e['date'],
            previous_time=e['time'],
            date=destination,
            weekday=date.fromisoformat(destination).weekday(),
            time=t,
            end=context.ends.get(t, ''),
            changed=True,
            change_url=url,
        )
        if room:
            old._set_room(e, room)
    return len(matches), 'Исходные пары однозначно найдены по преподавателю, дате и числу занятий'


def apply_room_or_cancellation(matches, op, a, room, url, *, context=DEFAULT_CONTEXT):
    typ = op['type']
    if not matches or (a and {e['time'] for e in matches} != set(a)):
        raise ValueError('Не найдены все исходные занятия')
    if typ == 'cancel' and op.get('verified_single_slot_required'):
        if len(matches) != 1 or matches[0]['time'] not in context.ends:
            raise ValueError('В составной отмене не подтверждена ровно одна пара преподавателя по Excel')
    if (
        typ in ('room', 'cancel')
        and not a
        and not op.get('all_day')
        and len(matches) > 1
        and re.search(r'\b(?:занятие|лекция|практическое занятие|пара)\b', op['text'], re.I)
    ):
        raise ValueError('Указано одно занятие, найдено несколько')
    if typ == 'cancel' and not op['teachers'] and not op.get('all_day'):
        if len(matches) != len(a) or any(e.get('parallel_id') for e in matches):
            raise ValueError('Отмена по номеру пары не подтверждена однозначно')
    if (
        typ == 'room'
        and not op['teachers']
        and (len(matches) != (len(a) or 1) or any(e.get('parallel_id') for e in matches))
    ):
        raise ValueError('Смена аудитории по дисциплине неоднозначна')
    if typ == 'room' and not room:
        raise ValueError('Нет новой аудитории')
    if typ == 'cancel' and not op.get('all_day') and any(e.get('parallel_id') for e in matches):
        raise ValueError('Параллельные занятия требуют проверки')
    if (
        typ == 'cancel'
        and not op.get('all_day')
        and not op['teachers']
        and len({e['time'] for e in matches}) != len(matches)
    ):
        raise ValueError('Неоднозначная отмена')
    for e in matches:
        if typ == 'room':
            old._set_room(e, room)
        else:
            e['cancelled'] = True
        e.update(changed=True, change_url=url)
    return len(matches), 'Подтверждено расписанием Excel'


def confirm_undated_slots(entries, op, url, timeline, announced_at, *, context=DEFAULT_CONTEXT):
    """Use observed Excel slots only when a dated bulletin has no destination time."""
    source, destination = op['source_date'], op['destination_date']
    if (source == destination or not source or not destination or op['groups'] != [context.group]
            or len(op['teachers']) != 1 or op['rooms'] or announced_at is None
            or target_rows(entries, op, source, [], context=context)):
        raise ValueError('Новый номер пары не указан')
    done = sorted(target_rows(entries, op, destination, [], context=context), key=lambda r: r['time'])
    times = [r['time'] for r in done]
    if (not times or times != sorted(set(times)) or any(
            t not in context.ends or r.get('end') != context.ends[t] or r.get('parallel_id') or r.get('changed')
            for t, r in zip(times, done)) or any(
                r not in done and r['date'] == destination and r['time'] in times
                and r.get('group') == context.group and not r.get('cancelled') for r in entries)):
        raise ValueError('Новые пары не подтверждены однозначно')
    if not timeline or timeline[-1][0] < announced_at:
        raise ValueError('Новый номер пары не указан и нет истории Excel после объявления')
    for stamp, rows in reversed(timeline):
        if stamp < announced_at - 86400:
            break
        if not target_rows(rows, op, source, [], context=context):
            continue
        if stamp > announced_at:
            break
        prior_times = inferred_source_times(op, rows, len(times), context=context)
        explicit = slots(op, 'source', context=context)
        if not prior_times or (explicit and explicit != prior_times):
            break
        if verify_excel_transition(done, op, source, destination, prior_times, times, url, timeline, announced_at,
                                   after_announcement=True, context=context):
            for row, prior in zip(done, prior_times):
                row.update(previous_date=source, previous_time=prior, changed=True, change_url=url)
            return len(done), 'Новые часы подтверждены переходом между снимками Excel'
        break
    raise ValueError('Новый номер пары не указан и перенос не подтверждён историей Excel')


def resolve_operation(entries, op: Operation, url, periods,*,previous_base=(),previous_schedule=(),
                      excel_history=(),announced_at=None, neighbor=(), context=DEFAULT_CONTEXT):
    # Do not mutate an ordinary lesson when the bulletin identifies compensation.
    if op.get('compensatory') or re.search(r'\b(?:компенсационн\w+|восстановительн\w+)\s+(?:заняти\w+|лекци\w+|пар[аы]|практик\w+|семинар\w+)', op.get('text',''), re.I):
        raise ValueError('Компенсационное занятие требует отдельного подтверждения в Excel')
    if op.get('subgroup') or context.group not in op.get('groups',[]):
        raise ValueError('Не подтверждена принадлежность подгруппе')
    date_only_transfer = (op['type'] == 'transfer' and op.get('destination_date')
                          and not (op['destination_pairs'] or op['destination_times']))
    unresolved = [x for x in op['flags'] if x not in CONTEXT_FLAGS
                  and not (date_only_transfer and x == 'Новый номер пары не указан')]
    if unresolved:raise ValueError('; '.join(unresolved))
    typ=op['type']
    # Unhandled qualifiers must not silently broaden the requested mutation.
    if re.search(r'#|(?:\bкроме\b|\bза\s+исключением\b|\bесли\b|\bвозможно\b|\bпредварительно\b|\bдистанцион\w*|\bонлайн\b)',op['text'],re.I):
        raise ValueError('Дополнительные условия публикации требуют проверки')
    if re.search(r'\bпо\s+дисциплин[еы]\b',op['text'],re.I) and not op.get('subject_evidence'):
        raise ValueError('Не удалось однозначно определить дисциплину')
    # Date tokens are validated by the language parser against publication time.
    if typ not in ('room','cancel','transfer','scheduled','field_replacement'):raise ValueError('Тип изменения требует отдельной сверки')
    # The resolver handles one source and one destination date per operation.
    # Never silently use the first date from a multi-date announcement.
    if len(op.get('source_dates',[]))>1 or len(op.get('destination_dates',[]))>1:
        raise ValueError('Несколько дат требуют однозначного распределения занятий')
    source=op['source_date'];destination=op['destination_date']
    for d in (source,destination):
        if d and periods and not any(a<=date.fromisoformat(d)<=b for a,b in periods):
            raise ValueError('Дата вне учебного периода')
    if date_only_transfer:
        return confirm_undated_slots(entries, op, url, excel_history, announced_at, context=context)
    source_grid = context.slots
    source_ends = context.ends
    if context.group == DEFAULT_CONTEXT.group and 4 in op['source_pairs'] and typ in ('field_replacement', 'room', 'cancel'):
        # The 4иоз sheet lists 14:20–15:30 immediately before V on every weekday.
        # Require that interval on the actual date, since other cohorts start IV at 14:10.
        early = [r for r in entries if r.get('group') == context.group and r['date'] == source
                 and not r.get('cancelled') and r.get('time') in ('14:10', '14:20')]
        if early and all((r['time'], r.get('end')) == ('14:20', '15:30') for r in early):
            source_grid = {**context.slots, 4: '14:20'}
            source_ends = {**context.ends, '14:20': '15:30'}
    a=slots(op,'source',grid=source_grid, context=context);b=slots(op,'destination', context=context)
    interval=op.get('source_time_interval')
    if interval and (typ!='cancel' or a!=[interval[0]] or source_ends.get(a[0])!=interval[1]):
        raise ValueError('Границы отмены не подтверждены сеткой времени '+context.group)

    if typ == 'field_replacement':
        if any(time not in source_ends for time in a):
            raise ValueError('Время не подтверждено сеткой пар')
        if op.get('replacement_room'):
            if not a or a != sorted(set(a)):
                raise ValueError('Не определены пары совместной замены')
            for time in a:
                replace_slot_field(entries, op, [time], url, previous_base, previous_schedule, context=context)
            return len(a), 'Для каждой указанной пары подтверждены преподаватель и аудитория'
        return replace_slot_field(entries, op, a, url, previous_base, previous_schedule, context=context)
    if typ=='transfer' and (a!=sorted(set(a)) or b!=sorted(set(b))):
        raise ValueError('Порядок исходных или новых пар неоднозначен')
    if typ=='transfer' and source==destination and a and set(a)==set(b):raise ValueError('Исходные и новые пары совпадают')
    if typ=='transfer' and any(t not in context.ends for t in b):raise ValueError('Новое время не подтверждено сеткой пар '+context.group)
    if typ=='transfer' and not op['teachers']:raise ValueError('Не указан преподаватель изменения')
    subject_room = typ == 'room' and op['groups'] == [context.group] and len(op.get('subject_evidence', [])) == 1
    if subject_room and not a and not op['teachers']:
        # A missing slot is safe only for an unqualified room assignment.
        subject_room = bool(re.fullmatch(
            r'(?:сегодня|завтра|послезавтра|\d{1,2}[./]\d{1,2}(?:[./]\d{4})?)\s+'
            r'заняти[ея]\s+по\s+[«"][^»"]+[»"]\s+пройд(?:ут|[её]т)\s+в\s+ауд\.\s*\d{3,5}[А-Яа-я]?[.!]?',
            op['text'].strip(), re.I))
    if typ=='room' and not op['teachers'] and not subject_room:
        raise ValueError('Не указан преподаватель изменения')
    if typ=='cancel' and not op['teachers'] and not op.get('all_day') and not (a and len(op['groups'])==1 and re.match(r'^\s*(?:[IVX]+|\d+)\s*[-–]?\s*(?:я\s+)?пара\b',op['text'],re.I)):raise ValueError('Не указано, чьи занятия отменены')
    if not op['teachers'] and not (a or op.get('all_day') or subject_room):raise ValueError('Не определена исходная запись')
    if len(op['rooms'])>1:raise ValueError('Не определено распределение аудиторий')
    # An explicit exam/start clock may fall outside the teaching-pair grid.
    # Only confirm an exact existing row here; this branch cannot change it.
    if (typ == 'scheduled' and op['destination_times'] and not op['destination_pairs']
            and not op['rooms'] and not a):
        return confirm_scheduled_lesson(entries, op, destination, b, None, url, context=context)
    if any(t not in source_ends for t in a) or any(t not in context.ends for t in b):raise ValueError('Время не подтверждено сеткой пар '+context.group)
    room=op['rooms'][0] if op['rooms'] else None
    if typ == 'scheduled':
        return confirm_scheduled_lesson(entries, op, destination, b, room, url, context=context)
    if not source:raise ValueError('Исходная дата отсутствует')
    matches=target_rows(entries,op,source,a, context=context)
    if typ == 'transfer':
        evidence = TransferEvidence(previous_base, previous_schedule, excel_history, announced_at, neighbor)
        return apply_transfer(entries, op, matches, a, b, room, url, evidence, context=context)
    if typ == 'cancel' and not matches and op['teachers'] and op['groups'] == [context.group]:
        snapshot = late_calendar_snapshot(excel_history, announced_at)
        if snapshot is not None and not target_rows(snapshot, op, source, a, context=context):
            # A complete late workbook already lacks the explicitly cancelled
            # class. This verifies absence, not the historical cancellation.
            return 0, 'Отменённое занятие отсутствует в проверенном Excel'
    return apply_room_or_cancellation(matches, op, a, room, url, context=context)


def shared_slot_choices(entries, neighbor, op, *, context=DEFAULT_CONTEXT):
    """Enumerate both allocations of two explicitly announced practice slots."""
    if (context.group not in ('ИОЗ-231', 'ИОЗ-232')
            or any(context.pairs.get(n) != interval for n,interval in DEFAULT_CONTEXT.pairs.items())
            or any(n not in DEFAULT_CONTEXT.pairs for n in op['source_pairs'] + op['destination_pairs'])):
        return None
    peer_group = 'ИОЗ-232' if context.group == 'ИОЗ-231' else 'ИОЗ-231'
    pairs = op['destination_pairs']
    if (op['type'] != 'transfer' or op.get('kind') != 'practice' or op.get('subgroup')
            or set(op['groups']) != {context.group, peer_group}
            or len(op['teachers']) != 1 or len(op['rooms']) != 1
            or len(op['source_dates']) != 1 or len(op['destination_dates']) != 1
            or op['source_date'] == op['destination_date'] or op['destination_times']
            or len(pairs) != 2 or pairs != sorted(set(pairs)) or any(p not in context.slots for p in pairs)):
        return None
    cohorts = ((context.group, entries), (peer_group, neighbor))
    sources = [target_rows(rows, op, op['source_date'], slots(op, 'source', context=context), group=group, context=context)
               for group, rows in cohorts]
    if all(not source for source in sources):
        # Both originals disappeared. The two official, complementary destination
        # records establish allocation only. apply_transfer still verifies provenance.
        landed = [target_rows(rows, op, op['destination_date'], [context.slots[p] for p in pairs], group=group, context=context)
                  for group, rows in cohorts]
        if any(len(found) != 1 for found in landed):
            return None
        ours, theirs = (found[0] for found in landed)
        if (lesson_identity(ours)[1:] != lesson_identity(theirs)[1:] or ours['time'] == theirs['time']
                or any(r.get('room') != op['rooms'][0] or r.get('parallel_id') or r.get('changed')
                       for r in (ours, theirs))):
            return None
        return [(p, q) for p in pairs for q in pairs if context.slots[p] == ours['time'] and context.slots[q] == theirs['time']]
    if any(len(source) != 1 for source in sources):
        return None
    origins = [source[0] for source in sources]
    if (origins[0]['time'] == origins[1]['time']
            or lesson_identity(origins[0])[1:] != lesson_identity(origins[1])[1:]
            or any(r.get('parallel_id') or r.get('changed') for r in origins)):
        return None
    permitted = []
    for (group, rows), original in zip(cohorts, origins):
        allowed = set()
        for pair in pairs:
            occupants = [r for r in rows if r.get('group') == group and r['date'] == op['destination_date']
                         and r['time'] == context.slots[pair] and not r.get('cancelled')]
            if not occupants or (len(occupants) == 1 and same_lesson(occupants[0], original)
                                 and occupants[0].get('room') == op['rooms'][0]
                                 and not occupants[0].get('parallel_id') and not occupants[0].get('changed')):
                allowed.add(pair)
        permitted.append(allowed)
    return [(ours, theirs) for ours, theirs in (pairs, reversed(pairs))
            if ours in permitted[0] and theirs in permitted[1]]


def assign_shared_transfers(entries, neighbor, operations, *, context=DEFAULT_CONTEXT):
    # Two groups and two slots allow at most two separate practicals per group.
    # Work against one snapshot before any clause changes the candidate calendar.
    if len(operations) not in (1, 2):
        return operations
    if len({op.get('destination_date') for op in operations}) != 1:
        return operations
    try:
        choices = [shared_slot_choices(entries, neighbor, op, context=context) for op in operations]
    except ValueError:
        return operations
    if not all(choices):
        return operations
    solutions = [assignment for assignment in product(*choices)
                 if len({ours for ours, _ in assignment}) == len(operations)
                 and len({theirs for _, theirs in assignment}) == len(operations)]
    if not solutions:
        return operations
    result = []
    for i, op in enumerate(operations):
        projected = {assignment[i][0] for assignment in solutions}
        if len(projected) != 1:
            return operations
        pair, = projected
        # A matching class elsewhere in the range could be the actual destination.
        alternatives = target_rows(entries, op, op['destination_date'],
                                   [context.slots[p] for p in op['destination_pairs'] if p != pair], context=context)
        if alternatives:
            return operations
        # Keep the allocation visible even if the transfer itself still needs an older snapshot.
        when = date.fromisoformat(op['destination_date']).strftime('%d.%m')
        detail = (f"Для {context.group} подходит занятие {op['teachers'][0]} {when} в {context.slots[pair]}, "
                  f"ауд. {op['rooms'][0]}")
        result.append(dict(op, destination_pairs=[pair], allocation_detail=detail))
    return result


def expand_explicit_cancellation(op):
    """Only split cancellations with explicit date/slot assignments."""
    assignments=op.get('source_assignments',[])
    dates=op.get('source_dates',[])
    if op['type']!='cancel' or len(dates)<2 or not assignments:
        return [op]
    if op.get('all_day') or op.get('source_times') or op.get('subgroup') or not op.get('teachers'):
        return [op]
    if len(assignments)!=len(dates) or {x['date'] for x in assignments}!=set(dates):
        return [op]
    if any(not x['pairs'] or len(x['pairs'])!=len(set(x['pairs'])) for x in assignments):
        return [op]
    if set(p for x in assignments for p in x['pairs'])!=set(op['source_pairs']):
        return [op]
    flags=[f for f in op['flags'] if f not in ('Несколько дат без однозначного назначения','Дата не указана')]
    return [dict(op,source_date=x['date'],source_dates=[x['date']],source_pairs=x['pairs'],flags=flags)
            for x in assignments]


def reconcile(entries, post, periods=None, *, previous_base=(), previous_schedule=(),
              excel_history=(), neighbor=(), context=DEFAULT_CONTEXT) -> tuple[list, PostReport]:
    """Atomic per-post, never applies data to disk; no hypothetical group remapping."""
    # The cache only contains relevant public bulletins. Refuse attachments,
    # missing identity, unparsed group scope and partial publications.
    # Explicit target references must not be lost by malformed group headers.
    if any(row.get('group') != context.group for row in entries):
        raise ValueError('Смешанные данные групп')
    text=normalize(post.get('text',''))
    mentions_target=context.mentions(text)
    if post.get('attachments') or post.get('copy_history'):
        return copy.deepcopy(entries),{'status':'review' if mentions_target else 'irrelevant','reason':'Вложение требует проверки','operations':[]}
    if post.get('owner_id')!=-70091881 or not isinstance(post.get('id'),int) or not post.get('date'):
        return copy.deepcopy(entries),{'status':'review','reason':'Некорректный источник публикации','operations':[]}
    parsed=parse_post(post)
    def includes_group(groups):
        return any(g == context.group or g.startswith(context.group + '.') for g in groups)
    target=[op for op in parsed['operations'] if includes_group(op['groups'])]
    # Never promote course-wide labels, partial subgroup IDs, or a target
    # mentioned only in unparsed prose to the exact group.
    if not target:
        status='review' if context.mentions(post.get('text','')) else 'irrelevant'
        return copy.deepcopy(entries),{'status':status,'reason':f'Нет однозначной операции для {context.group}','operations':[]}
    trial = copy.deepcopy(entries)
    report: list[OperationReport] = []
    unresolved=[x['reason'] for x in parsed['unparsed'] if not x.get('groups') or includes_group(x['groups'])]
    if unresolved:
        return trial,{'status':'review','reason':'Не разобрана часть публикации: '+'; '.join(dict.fromkeys(unresolved)),'operations':[]}
    target=[op for op in target if op['type']!='reference'
            and not (op['type']=='notice' and op.get('intent')=='undated_extension')]
    if not target:
        return trial,{'status':'irrelevant','reason':'Указана ссылка, а не изменение занятия','operations':[]}
    if neighbor:
        target = assign_shared_transfers(entries, neighbor, target, context=context)
    failed=False
    url=f"https://vk.com/wall{post.get('owner_id','')}_{post['id']}"
    announced_at=max(post['date'],post.get('edited') or 0)
    for op in (item for original in target for item in expand_explicit_cancellation(original)):
        try:
            n,reason=resolve_operation(trial,op,url,periods,previous_base=previous_base,previous_schedule=previous_schedule,
                                       excel_history=excel_history,announced_at=announced_at, neighbor=neighbor, context=context)
            report.append({'type':op['type'],'status':'applicable' if n else 'confirmed','affected':n,'reason':reason})
        except ValueError as exc:
            failed = True
            reason = str(exc)
            if op.get('allocation_detail'):
                reason = f"{op['allocation_detail']}. {reason}"
            report.append({'type': op['type'], 'status': 'review', 'reason': reason})
    if failed:
        return copy.deepcopy(entries),{'status':'review','operations':report}
    status='applicable' if any(item['affected'] for item in report) else 'confirmed'
    return trial,{'status':status,'operations':report}
