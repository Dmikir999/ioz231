"""Tiny, dependency-free OOXML reader for the published ИОЗ-231 timetable.

Publish the verified ИОЗ-231 timetable from sheet '4иоз'. Optional peer evidence
is collected separately for VK reconciliation and never yields additional calendar rows.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import io
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.domain import GROUP
NS = {'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
PKG_NS = {'p':'http://schemas.openxmlformats.org/package/2006/relationships'}
DAYS = {'Пн':0,'Вт':1,'Ср':2,'Чт':3,'Пт':4,'Сб':5}
DATE_RX = re.compile(r'(?<!\d)(\d{1,2})\.(\d{2})(?!\d)')
TIME_RX = re.compile(r'(\d{1,2})[.:](\d{2})\s*[-–—]\s*(\d{1,2})[.:](\d{2})')
TYPE_RX = re.compile(r'\((лк|пр)\.\)',re.IGNORECASE)
TEACHER_RX = re.compile(r'\b(?:Доц\.|Проф\.|Ст\.?\s*пр\.)\s*[А-ЯЁ]\.[А-ЯЁ]\.\s*[А-ЯЁ][а-яё-]+',re.IGNORECASE)
ROOM_RX = re.compile(r'Ауд\.\s*(\d{3,5}[А-Яа-я]?)',re.IGNORECASE)
GROUP_NOTE_RX = re.compile(r'для\s+группы\s+([А-ЯЁ]{2,})\s*[-–—]?\s*(\d{3})(?!\d)',re.IGNORECASE)


def _str_cell(cell, shared):
    t = cell.get('t','')
    if t=='inlineStr':
        # Inline strings can contain formatting runs, just like shared strings.
        return ''.join(el.text or '' for el in cell.findall('x:is/x:t',NS) + cell.findall('x:is/x:r/x:t',NS))
    node=cell.find('x:v',NS)
    if node is None or node.text is None:
        return ''
    if t=='s':
        return shared[int(node.text)]
    return node.text


def _sheet_rows(blob:bytes, sheet_name='4иоз', *, merged_ranges=None):
    with ZipFile(io.BytesIO(blob)) as z:
        book=ET.fromstring(z.read('xl/workbook.xml'))
        rel_id=None
        for el in book.findall('.//x:sheets/x:sheet',NS):
            if el.get('name')==sheet_name:
                rel_id=el.get('{%s}id'%NS['r']);break
        if not rel_id:
            raise ValueError(f'В таблице отсутствует проверенный лист {sheet_name!r}; формат изменён')
        relationships=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        target=None
        for el in relationships.findall('p:Relationship',PKG_NS):
            if el.get('Id')==rel_id:
                target=el.get('Target');break
        if not target:raise ValueError('Не найден XML листа 4иоз')
        full_path=target.lstrip('/') if target.startswith('/') else 'xl/'+target
        if '..' in Path(full_path).parts:raise ValueError('Некорректная ссылка XML')
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            strings=ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in strings.findall('x:si',NS):
                shared.append(''.join(t.text or '' for t in si.findall('.//x:t',NS)))
        root=ET.fromstring(z.read(full_path))
        if merged_ranges is not None:
            merged_ranges.update(cell.get('ref') for cell in root.findall('.//x:mergeCell', NS))
        rows={}
        for r in root.findall('.//x:sheetData/x:row',NS):
            num=int(r.get('r'))
            cells={}
            for c in r.findall('x:c',NS):
                address=c.get('r') or ''
                col=re.match(r'[A-Z]+',address)
                if col:cells[col.group()]=_str_cell(c,shared)
            rows[num]=cells
        return rows


def _norm(text):
    return ' '.join(str(text).split()).strip()


def _segments(text):
    # The university separates alternatives within one cell by a spaced slash.
    return [part.strip() for part in re.split(r'\s+/\s+',_norm(text)) if part.strip()]


def _expand_segment(segment, day_number, start, end, source_row, warnings, periods, group=GROUP):
    types=list(TYPE_RX.finditer(segment))
    if not types:
        if DATE_RX.search(segment):warnings.append(f'Строка {source_row}: не определён тип пары; пропущено')
        return []
    subject=_norm(segment[:types[0].start()]).rstrip(' ,.;')
    if not subject or subject.startswith('для группы'):
        warnings.append(f'Строка {source_row}: не удалось определить дисциплину')
        return []
    teacher=TEACHER_RX.search(segment)
    room=ROOM_RX.search(segment)
    kind={'лк':'Лекция','пр':'Практика'}
    result=[]
    for idx,t in enumerate(types):
        section=segment[t.end():types[idx+1].start() if idx+1<len(types) else len(segment)]
        # Teacher name belongs to the whole slash-delimited segment, not the date list.
        # A note 'для группы ИОЗ-232' excludes only dates of this lesson kind.
        notes=GROUP_NOTE_RX.findall(section)
        if notes and group not in {f'{prefix.upper()}-{number}' for prefix, number in notes}:
            continue
        for m in DATE_RX.finditer(section):
            dd,mm=map(int,m.groups())
            candidates = []
            for first, last in periods:
                for year in range(first.year, last.year + 1):
                    try:
                        candidate = date(year, mm, dd)
                    except ValueError:
                        continue
                    if first <= candidate <= last:
                        candidates.append(candidate)
            if len(candidates) != 1 or candidates[0].weekday() != day_number:
                warnings.append(f'Строка {source_row}: проверьте дату {m.group(0)}, учебный период и день недели')
                continue
            when = candidates[0]
            item={'group':group,'date':when.isoformat(),'weekday':day_number,'time':start,'end':end,
                  'subject':subject,'kind':kind[t.group(1).lower()],
                  'teacher':_norm(teacher.group(0)) if teacher else '',
                  'room':room.group(1) if room else '',
                  'source':'base','source_sheet':'4иоз','source_row':source_row}
            key='|'.join([item['date'],item['time'],item['subject'],item['kind'],str(source_row)])
            item['id']=sha256(key.encode()).hexdigest()[:14]
            result.append(item)
    return result


DEFAULT_LAYOUT = {
    'header_row': 7, 'day_column': 'A', 'time_column': 'B',
    'group_column': 'C', 'neighbor_column': 'D', 'neighbor_group': 'ИОЗ-232',
    'elective_pairs': [['кв образовательное пространство столичного мегаполиса',
                        'кв организация проектной деятельности обучающихся при изучении обществознания']],
    'minimum_lessons': 40,
}


def parallel_electives(row_lessons, neighbor_content, day, start, end, rowno,
                       warnings, periods, sheet, elective_pairs, *, group=GROUP,
                       identify=None):
    """Complete only explicitly configured alternatives in the same Excel row.

    Both dates, times and lesson kinds must agree. Parse the borrowed cell for
    the target group, respecting explicit group restrictions. Existing lesson
    IDs are preserved; callers may supply their normal ID transformation.
    """
    def key(entry):
        return (entry['date'], entry['time'], entry['end'], entry['kind'],
                entry['subject'].casefold())

    anchors = {}
    existing = {}
    for entry in row_lessons:
        k = key(entry)
        if k in existing:
            raise ValueError('Неоднозначное занятие по выбору в строке Excel')
        existing[k] = entry
        alternative = elective_pairs.get(k[-1])
        if alternative:
            anchors[(*k[:-1], alternative)] = entry
    additions = []
    matched = set()
    if not anchors:
        return additions
    for segment in _segments(neighbor_content):
        title = TYPE_RX.split(segment, maxsplit=1)[0].strip(' ,.;')
        if title.casefold() not in elective_pairs.values():
            continue
        for other in _expand_segment(segment, day, start, end, rowno,
                                     warnings, periods, group):
            k = key(other)
            first = anchors.get(k)
            if first is None:
                continue
            if k in matched:
                raise ValueError('Повтор параллельного занятия в соседней колонке Excel')
            matched.add(k)
            other['source_sheet'] = sheet
            if identify is not None:
                other['id'] = identify(other)
            current = existing.get(k)
            if current is not None:
                if any(current.get(field) != other.get(field)
                       for field in ('teacher', 'room', 'id')):
                    raise ValueError('Противоречивые данные параллельного занятия')
                other = current
            else:
                additions.append(other)
            other['parallel_id'] = first['parallel_id'] = first['id']
    return additions


def parse_xlsx(blob:bytes, sheet, periods, layout=None, *, neighbor_entries=None):
    layout={**DEFAULT_LAYOUT, **(layout or {})}
    header=layout['header_row']
    day_col,time_col,group_col,neighbor_col=(layout[k] for k in ('day_column','time_column','group_column','neighbor_column'))
    if type(header) is not int or header<1 or len({day_col,time_col,group_col,neighbor_col})!=4 or not all(isinstance(c,str) and re.fullmatch(r'[A-Z]{1,3}',c) for c in (day_col,time_col,group_col,neighbor_col)):
        raise ValueError('Некорректная конфигурация колонок Excel')
    if type(layout['minimum_lessons']) is not int or layout['minimum_lessons']<1:
        raise ValueError('Некорректный минимальный размер расписания')
    elective_pairs={a.casefold():b.casefold() for a,b in layout['elective_pairs']}

    merged = set()
    rows=_sheet_rows(blob, sheet, merged_ranges=merged)
    if _norm(rows.get(header,{}).get(group_col,'')).upper().replace(' ','') != GROUP:
        raise ValueError('Ожидаемая группа ИОЗ-231 не обнаружена в колонке C листа 4иоз')
    if _norm(rows.get(header,{}).get(neighbor_col,'')).upper()!=layout['neighbor_group']:
        raise ValueError('Соседняя группа ИОЗ-232 не найдена в колонке D: формат таблицы изменился')
    day=None;start=end=''
    lessons=[];warnings=[]
    peer_rows=[];peer_warnings=[]
    for rowno in sorted(rows):
        if rowno<=header:continue
        row=rows[rowno]
        day_text=_norm(row.get(day_col,'')).rstrip('.')
        if day_text in DAYS:
            day=DAYS[day_text]; start=end=''
        time_text=_norm(row.get(time_col,''))
        m=TIME_RX.search(time_text)
        if m:
            sh,sm,eh,em=map(int,m.groups())
            if sh>23 or eh>23 or sm>59 or em>59:raise ValueError(f'Неизвестный формат времени в строке {rowno}')
            start=f'{sh:02d}:{sm:02d}';end=f'{eh:02d}:{em:02d}'
        if neighbor_entries is not None and day is not None and start:
            # Empty D is shared only when OOXML explicitly merges C and D on this row.
            shared_cell = f'{group_col}{rowno}:{neighbor_col}{rowno}' in merged
            for segment in _segments(row.get(group_col if shared_cell else neighbor_col, '')):
                peer_rows.extend(_expand_segment(segment, day, start, end, rowno,
                                                 peer_warnings, periods, layout['neighbor_group']))
        content=_norm(row.get(group_col,''))
        if not content or content in ('УЧЕБНЫЕ ГРУППЫ','ИОЗ-231'):
            continue
        if day is None or not start:
            warnings.append(f'Строка {rowno}: заполненная ячейка без дня/времени; пропущено')
            continue
        row_lessons = []
        for seg in _segments(content):
            items = _expand_segment(seg, day, start, end, rowno, warnings, periods)
            for item in items:
                item['source_sheet'] = sheet
            row_lessons.extend(items)
        lessons.extend(row_lessons)
        lessons.extend(parallel_electives(
            row_lessons, row.get(neighbor_col, ''), day, start, end, rowno,
            warnings, periods, sheet, elective_pairs))
    unique={}
    for e in lessons:
        # An identical lesson can be repeated in the XLSX only because of technical overlap;
        # don't duplicate cards for one subject and time.
        key=(e['date'],e['time'],e['subject'],e['kind'])
        if key in unique:
            warnings.append(f'Повтор занятия на {e["date"]} в {e["time"]}: {e["subject"]} (строки {unique[key]["source_row"]}, {e["source_row"]})')
            continue
        unique[key]=e
    output=sorted(unique.values(),key=lambda e:(e['date'],e['time'],e['subject']))
    if len(output)<layout['minimum_lessons']:raise ValueError(f'Найдено слишком мало занятий ({len(output)}); импорт остановлен для безопасности')
    if neighbor_entries is not None and not warnings and not peer_warnings:
        neighbor_entries.extend(peer_rows)
    return output,warnings
