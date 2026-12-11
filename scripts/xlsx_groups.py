"""Fail-closed extraction of additional groups from the same official workbook."""
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from scripts.xlsx_reader import (NS, DAYS, TIME_RX, TYPE_RX, DEFAULT_LAYOUT,
                                 _sheet_rows, _norm, _segments, _expand_segment, parallel_electives)
from scripts.group_context import GroupContext, DEFAULT_CONTEXT, GROUP_SPECS
from scripts.validation import validate_entries

GROUPS = tuple(GROUP_SPECS)
ROMAN = dict(zip(('I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII'),range(1,13)))
PAIR_LABEL = re.compile(r'^\s*(XII|XI|VIII|VII|VI|IX|IV|III|II|X|V|I|1[0-2]|[1-9])\s*(?:пара\s*)?[:.\-–—]?\s*$',re.I)

def normalized_header(value):
    return re.sub(r'[\s_‐-–—−]+','-',_norm(value).upper()).strip('-')

def col_number(col):
    result = 0
    for char in col:
        result = result * 26 + ord(char) - 64
    return result

def sheet_names(blob):
    with ZipFile(BytesIO(blob)) as archive:
        book = ET.fromstring(archive.read('xl/workbook.xml'))
        return [el.get('name') for el in book.findall('.//x:sheets/x:sheet',NS)]

def locate_group(blob, group):
    if group not in GROUPS:
        raise ValueError('Неизвестная группа')
    found = []
    for sheet in sheet_names(blob):
        merges = set()
        rows = _sheet_rows(blob, sheet, merged_ranges=merges)
        for rownum, cells in rows.items():
            for col,value in cells.items():
                if normalized_header(value) == group:
                    found.append((sheet,rownum,col,rows,merges))
    # A workbook may repeat the same group on exam, consultation, archive
    # or printable sheets. The teaching timetable is the course-specific
    # sheet, not whichever occurrence happens to be listed first.
    expected = GROUP_SPECS[group]['sheet']
    canonical = [x for x in found if re.sub(r'\s+', '', x[0]).casefold() == expected]
    coordinates = ', '.join(f'{sheet!r}!{col}{row}' for sheet,row,col,_,_ in found)
    # If the canonical sheet has more than one occurrence, prefer a real
    # header at the start of a timetable grid, never a group label in a body.
    if len(canonical)>1:
        headers=[x for x in canonical if x[1]==7]
        if len(headers)==1:
            canonical=headers
    if len(canonical)!=1:
        raise ValueError(f'{group}: не подтверждён единственный заголовок листа {expected}; найдено: {coordinates or "нет"}')
    import logging
    logging.getLogger('ioz231').info('%s: выбран лист %s!%s%s; совпадения: %s',group,canonical[0][0],canonical[0][2],canonical[0][1],coordinates)
    return canonical[0]

def group_cell(rows, merges, rownum, col):
    cell = rows[rownum].get(col,'')
    if cell:
        return cell
    # Only an explicit horizontal merge permits borrowing another column's value.
    for ref in merges:
        match = re.fullmatch(r'([A-Z]+)(\d+):([A-Z]+)(\d+)',ref or '')
        if not match:
            continue
        first,r1,last,r2 = match.groups()
        if int(r1)==int(r2)==rownum and col_number(first)<=col_number(col)<=col_number(last):
            return rows[rownum].get(first,'')
    return ''

def extract_group(blob, group, periods, *, minimum=40, elective_pairs=None):
    sheet,header,col,rows,merges = locate_group(blob,group)
    elective_map = {}
    peer_col = None
    if group == 'ИОЗ-232':
        # The primary parser defines the C -> D alternatives. Reverse the
        # mapping for D -> C; never borrow ordinary neighbouring lessons.
        pairs = DEFAULT_LAYOUT['elective_pairs'] if elective_pairs is None else elective_pairs
        elective_map = {b.casefold(): a.casefold() for a, b in pairs}
        peers = [c for c, value in rows[header].items()
                 if normalized_header(value) == 'ИОЗ-231']
        if elective_map and (len(peers) != 1 or peers[0] == col):
            raise ValueError('Не подтверждена колонка ИОЗ-231 для дисциплин по выбору')
        if elective_map:
            peer_col = peers[0]

    def identify(item):
        return sha256((group+'|'+sheet+'|'+item['id']).encode()).hexdigest()[:14]
    before = {c for cells in rows.values() for c in cells if col_number(c)<col_number(col)}
    day_cols = {c for c in before if sum(_norm(row.get(c,'')).rstrip('.') in DAYS for n,row in rows.items() if n>header)>=2}
    time_cols = {c for c in before if sum(bool(TIME_RX.search(_norm(row.get(c,'')))) for n,row in rows.items() if n>header)>=4}
    if len(day_cols)!=1 or len(time_cols)!=1 or day_cols==time_cols:
        raise ValueError(f'Неоднозначная сетка дней и времени {group}')
    day_col, = day_cols
    time_col, = time_cols
    last_time_row = max(n for n,row in rows.items() if n>header and TIME_RX.search(_norm(row.get(time_col,''))))
    warnings = []; entries = []; slots = {}; observed_times = set(); day = None; start = end = ''
    for rownum,row in sorted(rows.items()):
        if rownum<=header:
            continue
        day_text = _norm(row.get(day_col,'')).rstrip('.')
        if day_text in DAYS:
            day=DAYS[day_text];start=end=''
        text = _norm(row.get(time_col,''))
        match = TIME_RX.search(text)
        if match:
            sh,sm,eh,em = map(int,match.groups())
            if sh>23 or eh>23 or sm>59 or em>59:
                raise ValueError('Некорректное время пары')
            start,end = f'{sh:02d}:{sm:02d}',f'{eh:02d}:{em:02d}'
            if start>=end:
                raise ValueError('Некорректный интервал пары')
            observed_times.add(text)
            label = PAIR_LABEL.fullmatch(text[:match.start()].strip())
            number = None
            if label:
                token=label[1].upper()
                number=ROMAN.get(token,int(token) if token.isdigit() else None)
            else:
                # Recognize the university's existing confirmed pair grid only
                # by exact start AND end times, never by row position.
                known_grid = {4:GROUP_SPECS[group]['fourth'], **DEFAULT_CONTEXT.pairs}
                number=next((n for n,interval in known_grid.items() if interval==(start,end)),None)
            if number:
                if number in slots and slots[number]!=(start,end):
                    raise ValueError('Противоречивая сетка номеров пар')
                slots[number]=(start,end)
        cell = _norm(group_cell(rows,merges,rownum,col))
        if not cell:
            continue
        # Repeated day-block table headings are not teaching entries.
        if normalized_header(cell) in (group, 'УЧЕБНЫЕ-ГРУППЫ'):
            continue
        # A signed approval footer is not a class. Only accept the exact
        # administrative pattern below the last timetable slot.
        if rownum > last_time_row and re.fullmatch(r'_{3,}\s*директор\s+ИГН\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.\s*[А-ЯЁ][а-яё-]+', cell):
            continue
        if day is None or not start:
            raise ValueError(f'{group}: занятие без подтвержденного дня и времени, строка {rownum}')
        row_lessons = []
        for segment in _segments(cell):
            if not TYPE_RX.search(segment):
                warnings.append(f'Строка {rownum}: неизвестный формат занятия {segment[:100]!r}')
                continue
            items=_expand_segment(segment,day,start,end,rownum,warnings,periods,group)
            for item in items:
                item['source_sheet']=sheet
                item['id'] = identify(item)
            row_lessons.extend(items)
        entries.extend(row_lessons)
        if peer_col is not None:
            entries.extend(parallel_electives(
                row_lessons, group_cell(rows, merges, rownum, peer_col),
                day, start, end, rownum, warnings, periods, sheet, elective_map,
                group=group, identify=identify))
    if warnings:
        raise ValueError(f'{group}: '+ '; '.join(warnings[:5]))
    entries=validate_entries(entries,periods,group=group)
    import logging
    logging.getLogger('ioz231').info('%s: исходные интервалы %s; подтверждённые пары %s', group, sorted(observed_times), slots)
    if not slots:
        raise ValueError(f'{group}: не подтверждена сетка номеров пар')
    if len(entries)<minimum:
        raise ValueError(f'{group}: слишком мало занятий ({len(entries)})')
    return sorted(entries,key=lambda e:(e['date'],e['time'],e['subject'])),GroupContext(group,slots),sheet
