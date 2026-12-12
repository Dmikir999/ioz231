"""Read-only evidence for unresolved VK changes; never store the workbook or student lists."""
import json
import re
from hashlib import sha256
from scripts.engine import read_semester, fetch_mail_xlsx
from scripts.mail_recovery import recover
from scripts.xlsx_groups import locate_group, group_cell, extract_group, sheet_names
from scripts.xlsx_reader import _sheet_rows, TEACHER_RX, DATE_RX, TIME_RX

TARGETS = {
    'ИОЗ-232': {'Челнокова', 'Черненькая', 'Водолазов'},
    'ИЯЗ-231': {'Челнокова', 'Шаповал', 'Корчагина', 'Леонтьева'},
}
DATES = {'2026-11-03','2026-11-09','2026-11-27','2026-12-01',
         '2026-12-10','2026-12-11','2026-12-21','2026-12-22','2026-12-29'}
SUBGROUP = re.compile(r'(?:подгрупп[аыаеу]?\s*№?\s*\d+|\d+\s*[-–]?\s*(?:я|ая)?\s*подгрупп[аыаеу]?)', re.I)
EXAM = 'https://cloud.mail.ru/public/1sqN/9qKSuMxBf'


def main():
    _, source, periods = read_semester()
    blob = fetch_mail_xlsx(source)
    print('TEACHING_WORKBOOK_SHA256', sha256(blob).hexdigest())
    for group, surnames in TARGETS.items():
        sheet, header, col, rows, merges = locate_group(blob, group)
        entries, context, _ = extract_group(blob, group, periods)
        for row in entries:
            if row['date'] not in DATES or not any(name.casefold() in row['teacher'].casefold() for name in surnames):
                continue
            cell = group_cell(rows, merges, row['source_row'], col)
            # Output only structured teaching facts and explicit numeric subgroup
            # labels, never unrelated cells, contact details or student names.
            print('TEACHING', json.dumps({
                'group':group, 'sheet':sheet, 'cell':col+str(row['source_row']),
                **{k:row[k] for k in ('date','time','end','subject','teacher','kind','room')},
                'subgroup_labels_in_cell':SUBGROUP.findall(cell),
            }, ensure_ascii=False))
    try:
        exams = recover(EXAM, rounds=1)
    except (RuntimeError, ValueError, OSError) as exc:
        print('EXAM_SOURCE_UNAVAILABLE', type(exc).__name__)
        return
    print('EXAM_WORKBOOK_SHA256', sha256(exams).hexdigest())
    # Do not assume exam sheets use the teaching timetable layout.
    # Report only exact group/teacher/date/clock evidence on the same row.
    for sheet in sheet_names(exams):
        rows = _sheet_rows(exams, sheet)
        for num, cells in rows.items():
            text = ' '.join(cells.values())
            groups = [g for g in TARGETS if g.casefold() in text.casefold()]
            teachers = [m.group(0) for m in TEACHER_RX.finditer(text)]
            if groups and teachers:
                # Keep column-level evidence, not just flattened row text.
                # Only cells containing an explicit group, teaching staff or
                # a date/time/room are included; do not dump names/lists.
                selected = {}
                for col, value in cells.items():
                    matches = [g for g in TARGETS if g.casefold() in value.casefold()]
                    names = [m.group(0) for m in TEACHER_RX.finditer(value)]
                    tokens = re.findall(r'(?<!\d)\d{1,2}[.:]\d{2}(?!\d)', value)
                    rooms = re.findall(r'(?:ауд\.?\s*)(\d{3,5}[А-Яа-я]?)', value, re.I)
                    if matches or names or tokens or rooms:
                        selected[col] = {'groups':matches, 'teachers':names,
                                         'date_time_tokens':tokens, 'rooms':rooms}
                # Preserve the order and grouping of dates and group labels,
                # while masking all other words (never expose student lists).
                def layout(value):
                    return re.sub(r'[А-Яа-яЁёA-Za-z]+', 'x', value) if not value else re.sub(
                        r'[А-Яа-яЁёA-Za-z]+(?:[-_]\d{3})?', lambda m: m.group(0) if re.fullmatch(
                            r'[А-ЯЁ]{2,}[-_]\d{3}', m.group(0), re.I) else 'x', value)
                print('EXAM_ROW', json.dumps({'row':num, 'cells':selected,
                    'group_layout':{col:layout(value) for col,value in cells.items()
                                    if any(g.casefold() in value.casefold() for g in TARGETS)},
                    'subject_matches':{col:[subject for subject in ('История отечественной культуры',
                      'Логика и теория аргументации') if subject.casefold() in value.casefold()]
                      for col,value in cells.items() if any(subject.casefold() in value.casefold()
                      for subject in ('История отечественной культуры','Логика и теория аргументации'))}},
                      ensure_ascii=False))

if __name__ == '__main__':
    main()
