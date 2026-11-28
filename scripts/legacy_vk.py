"""Legacy interpreter kept for historical regression and compatibility only."""
from datetime import datetime, date
import re
import unicodedata
from scripts.domain import (TZ, GROUP, GROUP_RE, ANY_GROUP_RE, DATE_RE, TIME_RE, MONTH_RE,
                            WEEKDAYS, PAIR_TIMES, NUMBERED_TRANSFER_RE, _norm, _target,
                            parse_dates, parse_time, _set_room)

def detect_change(post):
    txt=_norm(post.get('text',''))
    if not _target(txt):return None
    id=post.get('id')
    if not isinstance(id,int):return None
    base={'post_id':id,'post_owner':post.get('owner_id',0),'text':txt[:600],
          'timestamp':post.get('date',0),'edited':post.get('edited',0),
          'url':f'https://vk.com/wall{post.get("owner_id", "")}_{id}'}
    post_year=datetime.fromtimestamp(post.get('date') or datetime.now(TZ).timestamp(),TZ).year
    dates=parse_dates(txt,post_year)
    def review(reason):return {**base,'status':'review','reason':reason,'lesson_dates':dates}
    target_lines = [_norm(line) for line in post.get('text', '').splitlines() if _target(line)]
    transfer = (NUMBERED_TRANSFER_RE.fullmatch(unicodedata.normalize('NFKC', target_lines[0]))
                if len(target_lines) == 1 and not post.get('attachments') else None)
    if transfer:
        old_dates = parse_dates(transfer['old_date'], post_year)
        new_dates = parse_dates(transfer['new_date'], post_year)
        if len(old_dates) != 1 or len(new_dates) != 1:
            return review('Не удалось распознать обе даты переноса')
        old_date, new_date = old_dates[0], new_dates[0]
        for day, when in ((transfer['old_day'], old_date), (transfer['new_day'], new_date)):
            if day and day.casefold() != WEEKDAYS[date.fromisoformat(when).weekday()]:
                return review('Дата переноса не совпадает с указанным днём недели')
        old_time, _ = PAIR_TIMES[transfer['old_pair'].upper()]
        new_time, new_end = PAIR_TIMES[transfer['new_pair'].upper()]
        if (old_date, old_time) == (new_date, new_time):
            return review('Исходная и новая пары совпадают')
        return {**base, 'status': 'candidate', 'teacher': transfer['teacher'],
                'date': old_date, 'time': old_time, 'new_date': new_date,
                'new_time': new_time, 'new_end': new_end,
                'lesson_dates': sorted({old_date, new_date})}
    groups=set(ANY_GROUP_RE.findall(txt))
    if groups-{'231'}:return review('В публикации несколько групп')
    if len(dates)!=1:return review('Нет одной однозначной даты')
    if post.get('attachments'):
        # Images and PDFs require OCR; cannot reliably infer the change from an attachment.
        return review('Публикация содержит вложение: требуется сверка с изображением/файлом')
    if re.search(r'замен[аеы]|вместо|изменени[ея]',txt,re.I) and not re.search(r'ауд|каб|время|перенос|отмен',txt,re.I):
        return review('Замена предмета или преподавателя требует проверки')
    cancel=bool(re.search(r'отмен(?:а|яется|ены|ена|ён)|не\s+состоится',txt,re.I))
    movement=re.search(r'\bс\s*(\d{1,2}[:.]\d{2})\s+на\s*(\d{1,2}[:.]\d{2})',txt,re.I)
    new_room=re.search(r'(?:в\s+(?:ауд(?:итории|\.)?|кабинете)\s*|ауд(?:итория|\.)?\s*[№#:]?\s*)(\d{3,5})',txt,re.I)
    is_room_change=bool(re.search(r'аудитор\w*\s*(?:измен|замен|перенос)|измен\w*\s+аудитор|вместо\s+аудитор|будет\s+в\s+ауд',txt,re.I))
    # Prefer old start time with explicit "с ... на ...". Otherwise require exactly one time.
    times=[parse_time(x.group()) for x in TIME_RE.finditer(DATE_RE.sub(' ',txt))]
    if movement:
        old=parse_time(movement.group(1));new=parse_time(movement.group(2))
    elif len(set(times))==1:
        old=times[0];new=''
    else:
        return review('Не указано единственное время занятия')
    if not old:return review('Не удалось определить время занятия')
    if not cancel and not movement and not (new_room and is_room_change):
        return review('Тип изменения неоднозначен')
    if movement and not new:return review('Новое время не распознано')
    if cancel and movement:return review('Одновременно отмена и перенос — нужна проверка')
    return {**base,'status':'candidate','date':dates[0], 'time':old,
            'new_time':new,'room':new_room.group(1) if (new_room and is_room_change) else '',
            'cancelled':cancel}


def teacher_room_change(post, schedule):
    """Apply a dated room bulletin only to the target group's own line."""
    lines = [line.strip() for line in post.get('text', '').splitlines() if line.strip()]
    if not lines or post.get('attachments') or not re.search(
        r'изменени[ея]\s+аудиторий', lines[0], re.I
    ):
        return None
    year = datetime.fromtimestamp(post.get('date') or datetime.now(TZ).timestamp(), TZ).year
    dates = parse_dates(lines[0], year)
    target_lines = [line for line in lines[1:] if _target(line)]
    if len(dates) != 1 or len(target_lines) != 1:
        return None
    match = re.fullmatch(
        r'(?P<groups>#[\w-]+(?:\s*,\s*#[\w-]+)*)\s*[—–-]\s*'
        r'занятия\s+(?:доц\.|проф\.|ст\.\s*пр\.)\s+'
        r'(?P<name>[А-ЯЁа-яё-]+)\s+(?:пройдут\s+)?в\s+ауд\.\s*'
        r'(?P<room>\d{3,5}[А-Яа-я]?)\.?', target_lines[0], re.I)
    if not match or not _target(match['groups']):
        return None
    matches = [entry for entry in schedule if entry['date'] == dates[0]
               and entry.get('teacher', '').casefold().endswith(' ' + match['name'].casefold())]
    if not matches or len({entry['teacher'] for entry in matches}) != 1:
        return None
    url = f"https://vk.com/wall{post['owner_id']}_{post['id']}"
    for entry in matches:
        _set_room(entry, match['room'])
        entry['change_url'] = url
    return url


def _matches_teacher(entry, name):
    # The bulletin uses the genitive form, while the spreadsheet uses the nominative.
    parts = _norm(entry.get('teacher')).casefold().split()
    if not parts:
        return False
    surname = parts[-1].rsplit('.', 1)[-1]
    name = name.casefold()
    if name == surname:
        return True
    if surname.endswith(('ов', 'ев', 'ин', 'ын')):
        return name == surname + 'а'
    if surname.endswith(('ова', 'ева', 'ина', 'ына')):
        return name == surname[:-1] + 'ой'
    return surname.endswith('ая') and name == surname[:-2] + 'ой'


def apply_numbered_transfer(schedule, change, periods):
    old_date, new_date = change['date'], change['new_date']
    old_day, new_day = date.fromisoformat(old_date), date.fromisoformat(new_date)
    if periods is not None and any(
        not any(first <= day <= last for first, last in periods) for day in (old_day, new_day)
    ):
        return 'Дата переноса за пределами учебного периода'

    active = [entry for entry in schedule if entry.get('group', GROUP) == GROUP and not entry.get('cancelled')]
    original = [entry for entry in active
                if entry['date'] == old_date and entry['time'] == change['time']
                and _matches_teacher(entry, change['teacher'])]
    destination = [entry for entry in active
                   if entry['date'] == new_date and entry['time'] == change['new_time']]
    if not original and len(destination) == 1 and _matches_teacher(destination[0], change['teacher']):
        # Excel can contain the change before the bulletin is read. Keep the existing card.
        lesson = destination[0]
    elif len(original) != 1:
        return f'Не найдена ровно одна исходная пара преподавателя: найдено {len(original)}'
    elif destination:
        return 'На новом времени уже есть занятие'
    else:
        lesson = original[0]
        lesson.update(date=new_date, weekday=new_day.weekday(),
                      time=change['new_time'], end=change['new_end'])

    lesson.update(previous_date=old_date, previous_time=change['time'],
                  changed=True, change_url=change['url'])
    return None


def apply_changes(entries,posts,periods=None):
    schedule=[dict(e) for e in entries]
    # Confirmed bulletin supplied by the group before the hashtag parser was fixed.
    for entry in schedule:
        if (entry['date'] == '2026-11-12' and entry.get('teacher') == 'Доц. М.В. Шенер'
                and entry.get('room') == '3503'):
            _set_room(entry, '3407')
    notices=[];applied=[]
    ordered=sorted(posts,key=lambda post:(post.get('date',0),post.get('edited',0),post.get('id',0)))
    for post in ordered:
        if post.get('owner_id') and isinstance(post.get('id'), int):
            url = teacher_room_change(post, schedule)
            if url:
                applied.append(url)
                continue
        change=detect_change(post)
        if not change:continue
        if change['status']!='candidate':notices.append(change);continue
        if 'new_date' in change:
            reason = apply_numbered_transfer(schedule, change, periods)
            if reason:
                notices.append({**change, 'status': 'review', 'reason': reason})
            else:
                applied.append(change['url'])
            continue
        # Match by the *original* timetable time, so edited VK messages don't cascade.
        matches=[i for i,e in enumerate(entries) if e['date']==change['date'] and e['time']==change['time']]
        if len(matches)!=1:
            notices.append({**change,'status':'review','reason':f'Не найдено ровно одной пары: найдено {len(matches)}'})
            continue
        idx=matches[0]
        if change['cancelled']:
            schedule[idx]['cancelled']=True
        else:
            if change['new_time']:
                schedule[idx]['previous_time']=entries[idx]['time']
                schedule[idx]['time']=change['new_time']
                # Do not guess new end time; keep the original duration as text, if necessary.
                schedule[idx]['end']=''
            if change['room']:
                _set_room(schedule[idx], change['room'])
            schedule[idx].pop('cancelled',None)
        schedule[idx]['changed']=True
        schedule[idx]['change_url']=change['url']
        applied.append(change['url'])
    schedule.sort(key=lambda e: (e['date'], e['time'], e['subject']))
    return schedule,notices,applied


