"""VK bulletin language parser. Extract evidence independently of the timetable.

This module deliberately never writes or changes a timetable. Group scope,
pair numbers, missing fields and conflicting weekdays are preserved for a
separate safe reconciliation stage. No times are assumed for pairs I-IV.
"""
from __future__ import annotations
import re
from datetime import date, datetime, timedelta
from scripts.vk_contract import ParsedPost
from scripts import domain as old
from scripts.group_context import group_pattern, GROUP_SPECS

from scripts.vk_scope import GROUP_ID, QUALIFIED_TAG, QUOTED, SCOPE_UNCLEAR, group_id, blocks, split_outside, outside_quotes
from scripts.vk_intent import negative_scope

PAIR_NUMBER={k:i for i,k in enumerate(('I','II','III','IV','V','VI','VII','VIII'),1)}
PAIR=r'(?:VIII|VII|VI|IV|III|II|I|V|[1-8])'
PAIR_RX=re.compile(r'(?<![\w])('+PAIR+r')(?:\s*[-–—]\s*('+PAIR+r'))?\s*(?:-?(?:я|й|ю|ой|е|ые|ых)\s+)?пар(?:а|у|е|ы|ах|ой|ами)?\b',re.I)
CLOCK=re.compile(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)')
RANK=r'(?:доц\.|проф\.|ст\.\s*(?:преп\.|пр\.)|асс\.|ассистент(?:а)?\b|преподавател[ья])'
NAME=r'[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)*'
TEACHER=re.compile(RANK+r'\s*(?:[А-ЯЁ]\.\s*){0,2}(?!не\b)('+NAME+r')',re.I)
BARE_TEACHER=re.compile(r'\b(?:занятия?|лекция|практика)\s+(?!по\b)('+NAME+r')\s+(?:пройдут|пройд[её]т|в\s+ауд|перен[её]с|отмен)',re.I)
ROOMS=re.compile(r'\b(?:ауд(?:итори[яиюе]|\.|ории)?|каб(?:инет[еа]|\.)?)\s*№?\s*(\d{3,5}[А-Яа-я]?(?:\s*(?:,|и|/)\s*\d{3,5}[А-Яа-я]?)*)(?!\d)',re.I)
MOVE=re.compile(r'\bперен[её]с\w*|\bперенос\b',re.I)
SCHEDULED=re.compile(r'\bназначен[оыа]?\b|\bпоставлен[оыа]\b|состо[ия]\w*|пройд[её]т|пройдут|будет|будут|\bначн(?:[её]тся|утся)\b',re.I)
CANCEL=re.compile(r'\b(?:отмен\w*|не\s+состо[ия]\w*|не\s+будет'
                  r'|не\s+(?:пройд[её]т|пройдут)|не\s+будут\s+(?:проводиться|проходить))\b',re.I)
DAY_NAMES=(
    ('понедельник','понедельника','понедельники'),('вторник','вторника','вторинка','вторники'),
    ('среда','среду','среды'),('четверг','четверга','четверги'),
    ('пятница','пятницу','пятницы'),('суббота','субботу','субботы'),
    ('воскресенье','воскресенья'))
WEEKDAY_INDEX={word:index for index,words in enumerate(DAY_NAMES) for word in words}
WEEKDAY_WORD=r'(?:'+'|'.join(WEEKDAY_INDEX)+r')'
THIS_WEEKDAY = re.compile(
    r'\b(?:в|во)\s+(?:этот|эту)\s+(?P<weekday>понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)\b',
    re.I)
NUMERIC_DATE=r'(?<!\d)\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?(?!\d)'
WEEKDAY_CLUSTER=re.compile(
    r'(?P<dates>'+NUMERIC_DATE+r'(?:\s*(?:,|\bи\b)\s*'+NUMERIC_DATE+r')*)'
    r'\s*\(\s*(?P<weekday>'+WEEKDAY_WORD+r')\s*\)',re.I)

SENTENCE=re.compile(r';|\n+|(?<=\.)(?<!практ\.)(?<!лекц\.)(?<!доц\.)(?<!проф\.)(?<!ст\.пр\.)(?<!ст\. пр\.)(?<!преп\.)(?<!ауд\.)\s+(?=(?:Так\s+же\s+заняти|Практ|Лекц|Заняти|Пара|Все\s+заняти|Вместо|Отмена|Перенос|Зач[её]т\s+у\s+группы|Зач[её]тные\s+занятия'
                        r'|Уточнены\s+расписани|В(?:о)?\s+'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE
                        +r'\s+(?:на\s+'+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?\s+пар(?:е|ах)\s+)?'
                        r'(?:в\s+ауд\.\s*\d{3,5}[А-Яа-я]?\s+)?'
                        r'(?:пройд[её]т|пройдут|состоится|состоятся)\s+заняти))',re.I)

DOTTED_START = re.compile(
    r'\b(?:в\s+)?ауд\.\s*\d{3,5}[а-яё]?\s+с\s+(?P<hour>[01]?\d|2[0-3])'
    r'(?P<separator>\.)(?:00|1[3-9]|[2-5]\d)(?=\s*[.!?]?(?:$|\n))',re.I)


def normalize(text):
    text=old.clean_vk_text(text)
    text=old.GROUP_RE.sub(old.GROUP,text)
    for group in GROUP_SPECS:
        if group == old.GROUP:
            continue
        text=group_pattern(group).sub(group, text)
    text=re.sub(r'\bдоцю\s+', 'доц. ',text,flags=re.I)
    # Recover an omitted rank dot only before an explicit capitalized name.
    # Do not rewrite quoted subject titles or a generic lower-case word.
    for match in reversed(list(re.finditer(
            r'\b(?i:доц|проф|асс)(?=\s+(?:[А-ЯЁ]\.\s*){0,2}'+NAME+r'\b)', outside_quotes(text)))):
        text = text[:match.end()] + '.' + text[match.end():]
    text=re.sub(r'\bзавтрашнее(?=\s+занятие\b)', 'завтра',text,flags=re.I)
    text=re.sub(r'\b(с\s+'+PAIR+r')\s+(на\s+'+PAIR+r'\s+пару\b)',
                r'\1 пары \2',text,flags=re.I)
    text=re.sub(r'(\bначн(?:[её]тся|утся)\s+в\s+([01]?\d|2[0-3]))\.([0-5]\d)(?!\d)',
                r'\1:\3',text,flags=re.I)
    # Normalize only explicit, conventional slot abbreviations.
    text=re.sub(r'(?<!\w)('+PAIR+r')\s*(?:-|–|—)\s*('+PAIR+r')\s*п\.(?=\s|[,;)]|$)',r'\1–\2 пары',text,flags=re.I)
    text=re.sub(r'(?<!\w)('+PAIR+r')\s*(?:-?(?:я|й|ю|ой)\s*)?п\.(?=\s|[,;)]|$)',r'\1 пара',text,flags=re.I)
    text=re.sub(r'\b(?:переносится|переносятся|перенести)\b','перенесено',text,flags=re.I)
    text=re.sub(r'('+PAIR+r')\s+парад\b',r'\1 пара',text,flags=re.I)
    for match in reversed(list(DOTTED_START.finditer(outside_quotes(text)))):
        index = match.start('separator')
        text = text[:index] + ':' + text[index+1:]
    return text

def pair_numbers(text):
    out=[]
    text = outside_quotes(text)
    # Historical room bulletins also put a numeric slot range after "пары".
    # Reject malformed ranges instead of treating them as an unrestricted day.
    for match in re.finditer(r'\bпар(?:ы|а|е|ах)\s*\(\s*(\d+)\s*(?:[-–—]\s*(\d+)\s*)?\)', text, re.I):
        a, b = int(match[1]), int(match[2] or match[1])
        if not 1 <= a <= b <= 8:
            raise ValueError('Некорректный диапазон пар в скобках')
        out.extend(range(a, b + 1))
    atom = PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?'
    listed = re.compile(r'(?<!\w)('+atom+r'(?:\s*(?:,|\bи\b)\s*'+atom+r')+)\s+(?=пар(?:ы|ах|у|а|е)\b)', re.I)
    text = listed.sub(lambda m: re.sub(r'\s*(?:,|\bи\b)\s*', ' парах ', m[1], flags=re.I)+' ', text)
    for m in PAIR_RX.finditer(text):
        def number(v):return int(v) if v.isdigit() else PAIR_NUMBER[v.upper()]
        a,b=number(m[1]),number(m[2] or m[1])
        if a>b:raise ValueError('Обратный диапазон пар')
        out.extend(range(a,b+1))
    return list(dict.fromkeys(out))

def time_values(text):
    return list(dict.fromkeys(f'{int(h):02d}:{m}' for h,m in CLOCK.findall(outside_quotes(text))))

CLOCK_RANGE = re.compile(
    r'\bс\s+([01]?\d|2[0-3])([:.])([0-5]\d)\s+(?:до|по)\s+'
    r'([01]?\d|2[0-3])([:.])([0-5]\d)(?=\s*\(\s*'+PAIR+r'\s+пара\s*\))',re.I)

def clock_ranges(text):
    for match in CLOCK_RANGE.finditer(text):
        # A dotted token can be a date. Require at least one unambiguous
        # clock token plus the written parenthesized pair marker.
        if ':' in (match[2],match[5]) or max(int(match[3]),int(match[6]))>12:
            yield match,(f'{int(match[1]):02d}:{match[3]}',f'{int(match[4]):02d}:{match[6]}')


def date_values(text,stamp):
    text=outside_quotes(text)
    ref=datetime.fromtimestamp(stamp,old.TZ).date()
    for match,_ in reversed(list(clock_ranges(text))):
        text=text[:match.start()]+' '+text[match.end():]
    out=[]
    for pattern in (old.DATE_RE,old.MONTH_RE):
        for m in pattern.finditer(text):
            day,month,year=m.groups()
            month=int(month) if pattern is old.DATE_RE else old.MONTHS[month.lower()]
            if year:
                yy=int(year)
                if yy<100:yy+=2000
                out.append(date(yy,month,int(day)).isoformat())
            else:
                candidates=[]
                for yy in (ref.year-1,ref.year,ref.year+1):
                    try:candidates.append(date(yy,month,int(day)))
                    except ValueError:pass
                if not candidates:raise ValueError('Некорректная дата в публикации')
                candidates.sort(key=lambda d:abs((d-ref).days))
                if len(candidates)>1 and abs((candidates[0]-ref).days)==abs((candidates[1]-ref).days):
                    raise ValueError('Неоднозначный год даты')
                if abs((candidates[0]-ref).days)>183:
                    raise ValueError('Год даты требует явного указания')
                out.append(candidates[0].isoformat())
    for word,delta in [('сегодня',0),('завтра',1),('послезавтра',2)]:
        if re.search(r'\b'+word+r'\b',text,re.I):out.append((ref+timedelta(days=delta)).isoformat())
    if re.search(r'\bсегодняшнего\s+дня\b', text, re.I):
        out.append(ref.isoformat())
    if re.search(r'^\s*сейчас\s+заняти[ея]\b', text, re.I):
        out.append(ref.isoformat())
    for match in THIS_WEEKDAY.finditer(text):
        delta = WEEKDAY_INDEX[match['weekday'].casefold()] - ref.weekday()
        if delta < 0:
            raise ValueError('Относительный день недели уже прошёл; нужна явная дата')
        out.append((ref + timedelta(days=delta)).isoformat())
    return list(dict.fromkeys(out))

def date_one(text,stamp,flags):
    ds=date_values(text,stamp)
    if len(ds)>1:flags.append('Несколько дат без однозначного назначения');return None
    if not ds:return None
    value=ds[0]
    for i,words in enumerate(DAY_NAMES):
        if any(re.search(r'\b'+w+r'\b',text,re.I) for w in words) and date.fromisoformat(value).weekday()!=i:
            flags.append('День недели противоречит дате: '+value)
    return value


def shared_slot_weekdays(text,stamp,dates):
    """Match only complete, unambiguous `date, date (weekday), ...` clusters.

    A label applies to the immediately preceding cluster. An incomplete list
    keeps the ordinary conservative check instead of dropping a weekday.
    """
    syntax=outside_quotes(text)
    matches=list(WEEKDAY_CLUSTER.finditer(syntax))
    if len(matches)<2 or syntax[:matches[0].start()].strip(' \t:—–-'):
        return None
    if not all(re.fullmatch(r'\s*,\s*',syntax[left.end():right.start()])
               for left,right in zip(matches,matches[1:])):
        return None
    tail=syntax[matches[-1].end():]
    if date_values(tail,stamp) or re.search(r'\b'+WEEKDAY_WORD+r'\b',tail,re.I):
        return None
    mapping={}
    for match in matches:
        weekday=WEEKDAY_INDEX[match['weekday'].casefold()]
        for when in date_values(match['dates'],stamp):
            if when in mapping:
                return None
            mapping[when]=weekday
    return mapping if set(mapping)==set(dates) else None


def weekday_conflicts(when,text,assignment):
    if assignment is not None:
        checks=[assignment[when]]
    else:
        checks=[i for i,words in enumerate(DAY_NAMES)
                if any(re.search(r'\b'+w+r'\b',text,re.I) for w in words)]
    actual=date.fromisoformat(when).weekday()
    return ['День недели противоречит дате: '+when] if any(day!=actual for day in checks) else []

ROOM_SWITCH = re.compile(r'\b(?:смена|замена)\s+аудитории\s*:?\s*(?:с|из)\s+'
                         r'(?:ауд\.\s*)?(\d{3,5}[а-я]?)\s+(?:на|в)\s+'
                         r'(?:ауд\.\s*)?(\d{3,5}[а-я]?)\s*[.!]?$', re.I)
ROOM_LOCATION = r'(?:в|во)\s+(?:ауд\.|аудитори[ию]|каб\.|кабинете)\s*№?\s*'
ROOM_NUMBER = r'\d{3,5}[А-Яа-я]?'
ROOM_CONTRAST = (
    re.compile(ROOM_LOCATION+r'(?P<new>'+ROOM_NUMBER+r')\s*,\s*а\s+не\s+'
               +ROOM_LOCATION+r'(?P<old>'+ROOM_NUMBER+r')\s*[.!]?$',re.I),
    re.compile(r'\bне\s+'+ROOM_LOCATION+r'(?P<old>'+ROOM_NUMBER+r')\s*,\s*а\s+'
               +ROOM_LOCATION+r'(?P<new>'+ROOM_NUMBER+r')\s*[.!]?$',re.I),
)
NAMED_TEACHER = RANK + r'\s*(?:[А-ЯЁ]\.\s*){0,2}' + NAME
TEACHER_SWITCH = re.compile(r'\bвместо\s+('+NAMED_TEACHER+r')\s+занятие\s+'
                            r'провед[её]т\s+('+NAMED_TEACHER+r')\s*[.!]?$', re.I)


TEACHER_AND_ROOM = re.compile(
    r'\b(?:пройдут|пройд[её]т)\s+заняти[ея]\s+(?P<new>'+NAMED_TEACHER+r')\s+вместо\s+заняти[яй]\s+'
    r'(?P<old>'+NAMED_TEACHER+r'),\s*ауд\.\s*(?P<room>'+ROOM_NUMBER+r')\s*[.!]?$', re.I)


def slot_prefix(text):
    for pattern in (old.MONTH_RE, old.DATE_RE, CLOCK, PAIR_RX):
        text = pattern.sub(' ', text)
    weekdays = '|'.join(word for names in DAY_NAMES for word in names)
    text = re.sub(r'\b(?:'+weekdays+r'|в|во|на|сегодня|завтра|послезавтра)\b', ' ', text, flags=re.I)
    return not text.strip(' \t,:—–-')


UNTITLED_ROOM_TEACHER = re.compile(
    r'(?:заняти[ея]|практические\s+занятия|лекци[яи])\s+'
    r'(?P<initials>(?:[А-ЯЁ]\.\s*){1,2})(?P<surname>'+NAME+r')\s+'
    r'пройд(?:[её]т|ут)(?:\s+на\s+'+PAIR+r'\s+пар(?:е|ах))?\s+'
    +ROOM_LOCATION+ROOM_NUMBER+r'[.!]?', re.I)


def parse_statement(text,header,stamp):
    flags=[]
    syntax=outside_quotes(text)
    # Keep multiword personal names when the second capitalized word is
    # directly followed by a lesson predicate. Do not truncate foreign names.
    def teacher_name(m):
        tail=text[m.end():]
        extra=re.match(r'\s+([А-ЯЁ][а-яё]+)(?=\s+(?:не\s+будет|не\s+состоится|не\s+состоятся|перенесен[оыа]|пройд[её]т|пройдут|в\s+ауд|на\s+' + PAIR + r'\b))',tail)
        return m[1]+(' '+extra[1] if extra else '')
    names=list(dict.fromkeys(teacher_name(m) for m in TEACHER.finditer(syntax)))
    bare_cancel=None
    if not names and CANCEL.search(syntax):
        bare_cancel=re.search(r'\b(?:заняти[йея]|лекци[ийя]|пар[ыу]?)\s+(?:у\s+)?('+NAME+r')'
                             r'\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.\s+(?:не\s+(?:будет|состо\w*|пройд\w*)|отмен\w*)',
                             syntax)
        if bare_cancel:
            names=[bare_cancel[1]]
    if not names:
        bare=BARE_TEACHER.search(syntax)
        if bare:names=[bare[1]]
    room_teacher = None
    if not names and re.search(r'изменени[ея]\s+аудиторий', header, re.I):
        room_teacher = UNTITLED_ROOM_TEACHER.fullmatch(syntax)
        if room_teacher:
            initials = re.sub(r'\s+', '', room_teacher['initials'])
            names = [initials+' '+room_teacher['surname']]
    rooms=[]
    for m in ROOMS.finditer(syntax):
        rooms.extend(re.findall(r'\d{3,5}[А-Яа-я]?',m[1]))
    rooms=list(dict.fromkeys(rooms))
    # A shared room for multiple named teachers is explicit, not ambiguous.
    if len(rooms)>1 or (len(names)>1 and not (len(rooms)==1 and re.search(r'изменени[ея]\s+аудиторий',header,re.I))):flags.append('Распределение преподавателей, пар и аудиторий требует сверки')
    kind='lecture' if re.search(r'\bлекц',syntax,re.I) else 'practice' if re.search(r'\bпракт|семинар',syntax,re.I) else None
    if re.search(r'\bэкзамен(?:а|у|ом|е|ы|ов|ам|ами|ах)?\b', syntax, re.I):
        kind = 'exam'
    result=dict(teachers=names,rooms=rooms,kind=kind,source_date=None,source_pairs=[],source_times=[],destination_date=None,destination_pairs=[],destination_times=[],flags=flags)
    result['source_dates']=[];result['destination_dates']=[]
    if room_teacher:
        result['teacher_with_initials'] = True
    result['teacher_evidence']=[m[0] for m in TEACHER.finditer(syntax)] or (
        [bare_cancel[0]] if bare_cancel else names[:])
    subject_prefix = (r'(?:дисциплин[аеуы]|предмет[ау]?|(?:заняти[еяй]|лекци[ияй]|практик[аи])'
                      r'(?:\s+' + NAMED_TEACHER + r')?\s+по)')
    result['subject_evidence']=re.findall(subject_prefix+r'\s*[«"]([^»"]+)[»"]',text,re.I)
    def source(fragment):
        result.update(source_date=date_one(fragment,stamp,flags),source_dates=date_values(fragment,stamp),source_pairs=pair_numbers(fragment),source_times=time_values(fragment))
        # Multiple source dates with their own explicit pair numbers.
        if len(result['source_dates'])>1:
            parts=re.split(r'\s+и\s+|,\s*(?=\d{1,2}[./]\d{1,2})',fragment)
            assigned=[]
            for part in parts:
                ds=date_values(part,stamp);ps=pair_numbers(part)
                if len(ds)==1 and ps:assigned.append({'date':ds[0],'pairs':ps})
            if len(assigned)==len(parts) and {x['date'] for x in assigned}==set(result['source_dates']):
                result['source_assignments']=assigned
    def destination(fragment):
        result.update(destination_date=date_one(fragment,stamp,flags),destination_dates=date_values(fragment,stamp),destination_pairs=pair_numbers(fragment),destination_times=time_values(fragment))
    switch = ROOM_SWITCH.search(syntax) or TEACHER_SWITCH.search(syntax)
    teacher_room = TEACHER_AND_ROOM.search(text)
    negative=negative_scope(text,header)
    room_contrast=next((m for pattern in ROOM_CONTRAST if (m:=pattern.search(syntax))),None)
    recovery = re.fullmatch(
        r'сегодняшние\s+(?:занятия|семинары|лекции)\s+'+NAMED_TEACHER+
        r'\s+будут\s+восстановлены\s+(?P<destination>.+)', text, re.I)
    if negative:
        intent, evidence, reason=negative
        result.update(type=intent,intent_evidence=evidence)
        source(text)
        if not result['source_dates']:
            result['source_date']=date_one(header,stamp,flags)
        flags.append(reason)
    elif recovery:
        result['type'] = 'transfer'
        source('сегодня')
        destination(recovery['destination'])
    elif (room_contrast and not MOVE.search(syntax) and not CANCEL.search(syntax)
          and (SCHEDULED.search(syntax) or re.search(r'изменени[ея]\s+аудиторий',header,re.I))):
        # The compared objects are rooms, not two points in time. Keep both
        # values and require the resolver to corroborate the old room.
        result.update(type='field_replacement',field='room',old_value=room_contrast['old'],
                      new_value=room_contrast['new'],rooms=[room_contrast['new']])
        if set(rooms)=={room_contrast['old'],room_contrast['new']} and len(names)<=1:
            distribution='Распределение преподавателей, пар и аудиторий требует сверки'
            if distribution in flags:
                flags.remove(distribution)
        source(syntax[:room_contrast.start()])
        if not result['source_dates']:
            result['source_date']=date_one(header,stamp,flags)
    elif re.search(r'\bпоменялись\s+местами[.!]?$', syntax, re.I) and len(names) == 2:
        result['type'] = 'swap'
        source(text)
        result.update(destination_date=result['source_date'], destination_dates=result['source_dates'][:],
                      destination_pairs=result['source_pairs'][:], destination_times=result['source_times'][:])
        flags.append('Обмен занятиями требует подтверждения их порядка в Excel')
    elif teacher_room and slot_prefix(text[:teacher_room.start()]):
        result.update(type='field_replacement', field='teacher', old_value=teacher_room['old'],
                      new_value=teacher_room['new'], replacement_room=teacher_room['room'])
        flags.clear()
        source(text[:teacher_room.start()])
    elif switch and slot_prefix(text[:switch.start()]):
        field = 'room' if switch.re is ROOM_SWITCH else 'teacher'
        result.update(type='field_replacement', field=field, old_value=switch[1], new_value=switch[2])
        if field == 'teacher':
            # Both teacher roles are explicit in this exact construction.
            flags.clear()
        source(text[:switch.start()])
    elif re.search(r'\b(?:сообщим|будет\s+сообщено)\s+(?:позже|отдельно)\b',text,re.I) and not CANCEL.search(syntax) and not MOVE.search(syntax):
        result['type']='pending'
        flags.append('Подробности будут опубликованы позднее')
    elif CANCEL.search(syntax) or re.match(r'^\s*убран[оы]\s+заняти[ея]\b', syntax, re.I):
        result['type']='cancel';source(text)
        windows=list(clock_ranges(syntax))
        if windows:
            if len(windows)!=1:
                flags.append('Указано несколько временных интервалов отмены')
            else:
                match,interval=windows[0]
                times_elsewhere=time_values(text[:match.start()]+text[match.end():])
                result['source_time_interval']=list(interval)
                result['source_times']=[interval[0]]
                if interval[0]>=interval[1] or times_elsewhere:
                    flags.append('Временной интервал отмены неоднозначен')
        if not result['source_date']:result['source_date']=date_one(header,stamp,flags)
        result['all_day']=bool(re.search(r'\bвсе\s+(?:пары|занятия)|\bзанятия\s+у\s+групп\b',text,re.I))
        # Unqualified genitive plural with a single date explicitly cancels
        # the group's whole day. Do not infer this for singular, scoped,
        # conditional, undated or partial cancellations.
        full_day = re.fullmatch(
            r'(?P<when>.+?)\s+занятий\s+не\s+будет[.!]?(?:\s+о\s+восстановлении\s+сообщим\s+(?:позже|отдельно)[.!]?)?',
            syntax, re.I)
        if (full_day and not QUOTED.search(text) and slot_prefix(full_day['when']) and len(result['source_dates']) == 1
                and not (names or rooms or result['subject_evidence'] or result['source_pairs'] or result['source_times'])):
            result['all_day'] = True
        if not names and not result['source_pairs'] and not result['source_times'] and not result['all_day']:
            flags.append('Объём отмены не указан')
        if MOVE.search(syntax):flags.append('Одновременно отмена и перенос')
    elif MOVE.search(syntax) or (names and re.search(r'\bсо?\s+.+?\s+на\s+',text,re.I) and not SCHEDULED.search(syntax)):
        if re.search(r'\bвместо\b.+,\s*а\s+со?\s+', syntax, re.I):
            raise ValueError('Не распределены все части составного переноса')
        result['type']='transfer'
        m=re.search(r'\bсо?\s+(.+?)\s+на\s+(.+)',text,re.I)
        if not m:
            relative_origin = re.fullmatch(
                r'сегодняшн(?:ее|яя|ие)\s+(?:компенсационн(?:ое|ая|ые)\s+)?'
                r'(?:заняти[ея]|лекци[яи])\s+'+NAMED_TEACHER+
                r'\s+перен[её]с[её]н[оыа]?\s+на\s+(.+)', syntax, re.I)
            only_destination = re.fullmatch(
                r'(?:заняти[ея]|лекци[яи]|консультаци[яи]|экзамен)\s+'+NAMED_TEACHER+
                r'\s+перен[её]с[её]н[оыа]?\s+на\s+(.+)', syntax, re.I)
            if relative_origin:
                source('сегодня');destination(relative_origin[1])
                if re.search(r'\b(?:время|ауд\.)\s+те\s+же\b|\bвремя\s+и\s+ауд\.\s+те\s+же\b', relative_origin[1], re.I):
                    flags.append('Сохранение исходного времени и аудитории требует сверки')
            elif only_destination:
                destination(only_destination[1])
            else:raise ValueError('Не определены части переноса')
        else:
            source(m[1]);destination(m[2])
        if (m and not result['source_dates'] and not result['destination_dates']
                and (result['source_pairs'] or result['source_times'])
                and (result['destination_pairs'] or result['destination_times'])):
            prefix = MOVE.sub(' ', TEACHER.sub(' ', text[:m.start()]))
            prefix = re.sub(r'\b(?:занятие|занятия|лекция|практика|пара|у)\b', ' ', prefix, flags=re.I)
            day = date_one(prefix, stamp, flags) if slot_prefix(prefix) else None
            if day:
                result.update(source_date=day, destination_date=day, same_day_inferred=True)
        if not result['source_dates'] and result['destination_date'] and result['source_pairs']:
            result['source_date']=result['destination_date']
            result['same_day_inferred']=True
        if not result['destination_dates'] and result['source_date'] and result['destination_pairs']:
            result['destination_date']=result['source_date']
            result['same_day_inferred']=True
    elif re.search(r'\bвместо\s+(?:дисциплины|предмета)\b',text,re.I):
        result['type']='subject_replacement';source(text)
        result['subjects']=re.findall(r'[«"]([^»"]+)[»"]',text)
        if len(result['subjects'])!=2:flags.append('Не определены обе дисциплины')
    elif re.search(r'\bвместо\b.*\bпровед[её]т',text,re.I):
        result['type']='teacher_replacement';source(text)
        if len(names)!=2:flags.append('Не определены оба преподавателя')
    elif SCHEDULED.search(syntax) and re.search(r'\bвместо\b',syntax,re.I):
        result['type']='transfer'
        before,after=re.split(r'\bвместо\b',text,maxsplit=1,flags=re.I)
        # "вместо 09.12" is source after the marker; "вместо 09.12 пройдут ..." reverses it.
        following=re.search(r'\b(?:пройд[её]т|пройдут|состоится|состоятся|будет|будут)\b',after,re.I)
        secondary = re.fullmatch(r'(?P<origin>[^,;]+),\s*когда\s+(?P<other>.+)',after,re.I)
        if (secondary and SCHEDULED.search(before) and date_values(before,stamp)
                and date_values(secondary['origin'],stamp) and SCHEDULED.search(secondary['other'])):
            source(secondary['origin']);destination(before)
            flags.append('На исходную дату назначено другое занятие; требуется отдельная сверка')
        elif (following and slot_prefix(before) and len(date_values(before,stamp)) == 1
              and re.fullmatch(r'\s*'+NUMERIC_DATE+r'\s+заняти[ея]\s+'+NAMED_TEACHER+r'\s*',
                               after[:following.start()], re.I)
              and not date_values(after[following.end():],stamp)):
            # "09.06 вместо 21.04 занятия преподавателя пройдут ...": the
            # new date is before the contrast, not after the predicate.
            source(after[:following.start()]);destination(before+' '+after[following.end():])
        elif following and date_values(after[:following.start()],stamp):
            source(after[:following.start()]);destination(after[following.end():])
        else:
            source(after);destination(before)
        bare_pair=re.fullmatch(r'\s*('+PAIR+r')(?:\s*[-–—]\s*('+PAIR+r'))?\s*[).!]*\s*',after,re.I)
        if bare_pair and not result['source_pairs']:
            result['source_pairs']=pair_numbers(bare_pair[0].strip(' ).!')+' пары')
        if not result['source_date'] and result['source_pairs'] and result['destination_date'] and not date_values(after,stamp):
            result['source_date']=result['destination_date'];result['same_day_inferred']=True
    elif SCHEDULED.search(syntax) and re.search(r',?\s+а\s+не\s+',syntax,re.I):
        before,after=re.split(r',?\s+а\s+не\s+',syntax,maxsplit=1,flags=re.I)
        if not slot_prefix(after.rstrip(' .!?')):
            # A correction may instead contrast a lecturer, mode, or campus.
            # Do not project those words onto a time transfer.
            result['type']='comparison_review'
            source(before)
            flags.append('Не определено, меняются время занятия или другие сведения')
        else:
            result['type']='transfer'
            source(after);destination(before)
            if (not result['source_dates'] and result['destination_date']
                    and (result['source_pairs'] or result['source_times'])):
                result['source_date']=result['destination_date']
                result['same_day_inferred']=True
    elif re.fullmatch(r'(?:с датами (?:сессии|экзаменационной сессии|зач[её]тных занятий) можно ознакомиться'
                      r'|даты зач[её]тных занятий)\s+по ссылке в закрепл[её]нном посте[.!]?',text.strip(),re.I):
        result['type']='reference'
    elif re.fullmatch(
        r'(?:с расписанием можно ознакомиться по ссылке в закрепл[её]нном посте[.!]'
        r'|расписание размещено по ссылке,)\s+вкладка\s+'
        + r'(?:' + QUOTED.pattern + r')' + r'[.!]?',
        text.strip(), re.I
    ):
        result['type']='reference'
    elif re.fullmatch(r'расписание экзаменационной сессии опубликовано по ссылке в закрепл[её]нном посте[.!]?', syntax, re.I):
        result['type']='reference'
    elif (
        re.fullmatch(r'расписание (?:понедельников|вторников|сред|четвергов|пятниц|суббот|воскресений) изменено[.!]?', syntax, re.I)
        or re.fullmatch(r'в расписание (?:понедельников|вторников|сред|четвергов|пятниц|суббот|воскресений) внесены правки по занятиям '+NAMED_TEACHER+r'[.!]?', syntax, re.I)
        or re.fullmatch(r'занятия\s+'+NAMED_TEACHER+r'\s+уточнены[.!]?', syntax, re.I)
        or re.fullmatch(r'занятия по дисциплине\s+(?:'+QUOTED.pattern+r')\s+уточнены[.!]?', text.strip(), re.I)
        or re.fullmatch(r'уточнены занятия по дисциплине\s+(?:'+QUOTED.pattern+r')(?:\s+по\s+'+RECURRING_DAYS+r')?[.!]?', text.strip(), re.I)
        or re.fullmatch(r'в расписание\s+(?:понедельников|вторников|сред|четвергов|пятниц|суббот|воскресений)'
                     r'(?:\s+в\s+[а-яё]+(?:\s+и\s+[а-яё]+)?)?\s+внесены\s+необходимые\s+изменения'
                     r'(?:\s+на\s+'+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?\s+пар(?:е|ах))?[.!]?',
                     syntax, re.I)
        or re.fullmatch(r'в расписание на следующей неделе внес[её]н ряд уточнений[.!]?',
                        syntax, re.I)
        or re.fullmatch(r'занятия\s+'+NAMED_TEACHER+r'\s+по\s+'+RECURRING_DAYS
                        +r'\s+начнутся\s+позже[.!]\s+даты\s+в\s+расписании\s+уточнены[.!]?',
                        syntax, re.I)
    ):
        # The post identifies the scope, but the new dates or slots are only in Excel.
        result['type']='notice';source(text)
        flags.append('В публикации нет деталей изменений; требуется сверка с Excel')
    elif (re.search(r'\b(?:уточнены\s+расписания|изменения\s+в\s+расписании|расписание\s+скорректировано|в расписани[еи]\b.{0,80}\bвнесены изменения|уточнены\s+даты(?:\s+и\s+время)?\s+(?:проведения\s+)?(?:обязательных\s+)?(?:занятий|лекций|семинаров))\b',text,re.I)
          and not SCHEDULED.search(syntax)):
        result['type']='notice';source(text)
        flags.append('В публикации нет деталей изменений; требуется сверка с Excel')
    elif SCHEDULED.search(syntax) and re.search(r'\bтолько\b',text,re.I):
        result['type']='restriction';destination(text)
        flags.append('Указано только оставшееся занятие; отменяемые пары нужно сверить')
    elif SCHEDULED.search(syntax) and re.search(r'\bконсультаци[яи]\b', syntax, re.I) and time_values(syntax):
        result['type'] = 'scheduled'
        destination(text)
        flags.append('Назначенная консультация требует сверки с расписанием сессии')
    elif rooms and (re.search(r'\bвпредь\b',syntax,re.I)
                   or (not header and not date_values(syntax, stamp) and not pair_numbers(syntax)
                       and re.fullmatch(r'занятия '+NAMED_TEACHER+r' будут проходить в ауд\. \d{3,5}[.]?', syntax, re.I))
                   or (re.search(r'\bпо\s+'+RECURRING_DAYS+r'\b',syntax,re.I)
                       and re.search(r'\bбудут\s+проходить\b',syntax,re.I)
                       and not date_values(syntax,stamp))):
        result['type']='room_from';result['source_date']=datetime.fromtimestamp(stamp,old.TZ).date().isoformat()
        flags.append('Постоянная смена аудитории: проверить учебный период и все будущие занятия')
    elif re.search(r'изменени[ея]\s+аудиторий',header,re.I) or (rooms and not pair_numbers(text) and not re.search(r'\bвпредь\b',text,re.I) and re.search(r'в\s+ауд|аудитор',text,re.I)):
        result['type']='room';source(text)
        if not result['source_date']:result['source_date']=date_one(header,stamp,flags)
        if not rooms:flags.append('Не указана аудитория')
    elif SCHEDULED.search(syntax) and (pair_numbers(text) or time_values(text) or ((names or result['subject_evidence']) and date_values(text,stamp))):
        result['type']='scheduled';destination(text)
        flags.append('Не указано, является ли занятие новым или перенесённым')
        if not result['destination_pairs'] and not result['destination_times']:flags.append('Новый номер пары не указан')
    else:
        raise ValueError('Не определён тип изменения')
    if result['source_date'] and not result['source_dates']:result['source_dates']=[result['source_date']]
    if result['destination_date'] and not result['destination_dates']:result['destination_dates']=[result['destination_date']]
    if result['type']=='transfer':
        if not result['source_date']:flags.append('Исходная дата не указана')
        if not result['source_pairs'] and not result['source_times']:flags.append('Исходный номер пары не указан')
        if not result['destination_date']:flags.append('Новая дата не указана')
        if not result['destination_pairs'] and not result['destination_times']:flags.append('Новый номер пары не указан')
    elif result['type'] in ('scheduled','restriction'):
        if not result['destination_date']:flags.append('Дата не указана')
    elif result['type'] not in ('pending','reference','notice','withdrawal','denial','limited_negation','comparison_review') and not result['source_date']:flags.append('Дата не указана')
    if not names and result['type']=='room' and not (result['source_pairs'] or result['source_times'] or result['subject_evidence']):
        flags.append('Преподаватель или номер пары не указан')
    # Conditional or tentative announcements are not confirmed timetable changes.
    if re.search(r'\b(?:предварительно|ориентировочно|возможно|под\s+вопросом|при\s+условии|в\s+случае|планируется|если)\b',header+' '+text,re.I):
        flags.append('Условное или предварительное изменение требует подтверждения')
    if re.search(r'\bподгрупп\w*\b', header, re.I):
        flags.append('Ограничение по подгруппе в заголовке требует сверки')
    if result['type']=='transfer' and re.search(r'\bне\s+(?:(?:будет|будут)\s+)?перен[еёо]с', text, re.I):
        flags.append('В сообщении отрицается перенос')
    result['flags']=list(dict.fromkeys(flags))
    # Preserve missing fields as missing, not as recognition errors. They remain
    # blocking flags for the independent reconciliation stage.
    result['context_needed']=[f for f in result['flags'] if f in (
        'Исходный номер пары не указан',
        'Не указано, является ли занятие новым или перенесённым',
        'Указано только оставшееся занятие; отменяемые пары нужно сверить',
        'Постоянная смена аудитории: проверить учебный период и все будущие занятия')]
    result['text_issues']=[f for f in result['flags'] if f not in result['context_needed']]
    return result

SUBGROUP_NUM = r'(?:\d+)(?:-й|-ой|-я|-ая)?\s+подгрупп[аыоеу](?:й)?'
RESTRICTION_ARM = re.compile(r'^для\s+(' + SUBGROUP_NUM + r')\s+(?:пройд[её]т|пройдут|будет|будут)\s+только\s+на\s+', re.I)

def split_restriction(text, stamp):
    arms=re.split(r',\s*а\s+(?=для\s+)',text,flags=re.I)
    if len(arms)==1:
        return [text]
    first,*other=arms
    teacher=TEACHER.search(first)
    dates=date_values(first,stamp)
    if not teacher or len(dates)!=1 or not re.search(r'для\s+'+SUBGROUP_NUM,first,re.I):
        return [text]
    if not re.search(r'\bтолько\b',first,re.I) or not all(RESTRICTION_ARM.match(arm) for arm in other):
        return [text]
    if any(date_values(arm,stamp) or TEACHER.search(arm) for arm in other):
        return [text]
    # Preserve the shared qualifier and weekday checks, but not the first subgroup or pair.
    prefix=first[:teacher.end()]
    return [first,*[prefix+' '+arm for arm in other]]

# Two named teachers, each immediately attached to its own pair. The shared
# date and predicate can be repeated; the final room belongs only to its arm.
NAMED_SLOT = r'на\s+'+PAIR_RX.pattern
NAMED_LESSON = r'заняти[ея]\s+'+NAMED_TEACHER
SLOT_PREDICATE = r'(?:состоится|состоятся|пройд[её]т|пройдут)'
TWO_TEACHER_SLOT_CUT = re.compile(r'(?:,\s*(?:(?:а|и)\s+)?|\s+и\s+)(?='+NAMED_SLOT+r'\s+)',re.I)
FIRST_TEACHER_SLOT = re.compile(
    r'(?P<prefix>.*?)\b(?P<slot>'+NAMED_SLOT+r')\s+(?P<verb>'+SLOT_PREDICATE+r')\s+'
    +NAMED_LESSON+r'(?:\s*[,]?\s*'+ROOM_LOCATION+ROOM_NUMBER+r')?\s*$',re.I)
NEXT_TEACHER_SLOT = re.compile(
    NAMED_SLOT+r'\s+(?:'+SLOT_PREDICATE+r'\s+)?'+NAMED_LESSON+r'(?:\s*[,]?\s*'+ROOM_LOCATION+ROOM_NUMBER+r')?\s*[.!]?$',re.I)


def split_named_teacher_slots(part):
    arms=list(split_outside(TWO_TEACHER_SLOT_CUT,part))
    if len(arms)!=2 or not NEXT_TEACHER_SLOT.fullmatch(arms[1].strip()):
        return None
    match=FIRST_TEACHER_SLOT.fullmatch(arms[0])
    if not match:
        return None
    prefix=match['prefix'].strip()
    if not (old.DATE_RE.search(prefix) or old.MONTH_RE.search(prefix)
            or re.search(r'\b(?:сегодня|завтра|послезавтра)\b', prefix, re.I)):
        return None
    if not slot_prefix(prefix.translate(str.maketrans('()','  '))):
        return None
    second = arms[1].strip()
    predicate = '' if re.search(SLOT_PREDICATE, second, re.I) else match['verb']+' '
    return arms[0],prefix+' '+predicate+second


DATED_SCHEDULE_ARM = re.compile(
    r'(?P<prefix>.*?)\b'+NAMED_LESSON+r'\s+'+SLOT_PREDICATE+r'\s+'
    +NAMED_SLOT+r'\s+'+ROOM_LOCATION+ROOM_NUMBER+r'\s*$', re.I)
ELLIPTICAL_SCHEDULE_ARM = re.compile(
    NAMED_LESSON+r'\s+(?P<slot>'+NAMED_SLOT+r')\s+'+ROOM_LOCATION+ROOM_NUMBER+r'\s*[.!]?$', re.I)
ELLIPTICAL_TRANSFER_ARM = re.compile(
    r'(?P<lesson>'+NAMED_LESSON+r')\s+(?P<details>со?\s+.+?\s+на\s+.+?)\s*$', re.I)


def split_contrasting_lessons(part):
    arms = list(split_outside(re.compile(r',\s*а\s+(?='+NAMED_LESSON+r')', re.I),part))
    if len(arms) != 2:
        return None
    first, second = arms
    scheduled = DATED_SCHEDULE_ARM.fullmatch(first)
    if scheduled and ELLIPTICAL_SCHEDULE_ARM.fullmatch(second):
        prefix = scheduled['prefix'].strip()
        if (len(list(old.DATE_RE.finditer(prefix))) + len(list(old.MONTH_RE.finditer(prefix))) == 1
                and slot_prefix(prefix.translate(str.maketrans('()','  ')))):
            return first, prefix+' пройдут '+second
    transfer = ELLIPTICAL_TRANSFER_ARM.fullmatch(second)
    if transfer and re.search(r'\bперенесен[оыа]\b',first,re.I) and TEACHER.search(first):
        return first, transfer['lesson']+' перенесено '+transfer['details']
    return None


def split_clauses(body,header):
    # Split an explicit room list only when each side has its own named lesson.
    chunks=[]
    for part in split_outside(SENTENCE,body):
        teacher_slots=split_named_teacher_slots(part) or split_contrasting_lessons(part)
        if teacher_slots:
            chunks.extend(teacher_slots)
            continue
        if re.search(r'изменени[ея]\s+аудиторий',header,re.I):
            # The second teacher may be introduced by «а занятия».
            # Keep restrictions such as «а не» inside the original clause.
            chunks.extend(re.split(r',\s*(?:а\s+)?(?=(?:практ\.\s*)?(?:занятия?|лекци[яи])\s+)',part,flags=re.I))
        else:
            # In a transfer bulletin a second clause can inherit its explicitly
            # named teacher, but not a date or a pair from the first clause.
            m=re.search(r',\s*а\s+(?=(?:практ\.\s*)?(?:практическое\s+)?занятие\s+с)',part,re.I)
            if m and TEACHER.search(part[:m.start()]):
                first,second=part[:m.start()],part[m.end():]
                teacher=TEACHER.search(first)[0]
                room=ROOMS.search(second)
                # A trailing room may apply only to the second clause. Do not copy it.
                second=re.sub(r'(\bзанятие)\s+(?=с\b)',lambda x:x[1]+' '+teacher+' ',second,count=1,flags=re.I)
                chunks.extend([first,second])
            else:
                # A clause with a new pair range and a second named teacher has
                # its own slot; inherit the date only when there is exactly one
                # explicit date in the entire sentence.
                m=re.search(r',\s*(?=на\s+'+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?\s+пар)',part,re.I)
                if m and TEACHER.search(part[:m.start()]) and TEACHER.search(part[m.end():]) and SCHEDULED.search(part[m.end():]):
                    first,second=part[:m.start()],part[m.end():]
                    dates_in_first=list(old.DATE_RE.finditer(first))
                    if len(dates_in_first)==1 and not old.DATE_RE.search(second):
                        second=dates_in_first[0][0]+' '+second
                        chunks.extend([first,second])
                    else:chunks.append(part)
                else:chunks.append(part)
    return chunks

NAMED_GROUP = re.compile(r'\bгрупп(?:а|ы|ой|е|у)\s+#?'+GROUP_ID+r'\b', re.I)
WRITTEN_GROUP = re.compile(r'\b[А-ЯЁA-Z]{2,}[-_]\d{1,3}(?:\.\d+)?[мМзЗ]?\b', re.I)
GROUP_SLOT = re.compile(PAIR_RX.pattern + r'\s+(?:с\s+группой|для\s+группы)\s+'
                        r'(?P<group>'+GROUP_ID+r'|[А-ЯЁA-Z]{2,})\b', re.I)
# A bare group may qualify one named lesson under a cohort heading, but a
# mention in prose or a quoted title cannot override the structural scope.
INLINE_LESSON_GROUP = re.compile(
    r'\b(?:заняти[ея]|лекци[яи]|практик[аи])\s+(?P<group>'+GROUP_ID+r')\s+(?='+RANK+r')',re.I)
COHORT_LABEL = re.compile(r'([А-ЯЁA-Z]{2,})-(\d{2})')
COHORT_MEMBER = re.compile(r'([А-ЯЁA-Z]{2,})-(\d{3})(?:\.\d+)?')


def cohort_contains(heading, group):
    if heading==group:
        return True
    outer=COHORT_LABEL.fullmatch(heading)
    member=COHORT_MEMBER.fullmatch(group)
    return bool(outer and member and outer[1]==member[1] and member[2].startswith(outer[2]))



def assigned_group_slots(op, fragment):
    """Split a dated destination list only if every arm identifies its group."""
    error = 'Не удалось однозначно распределить пары между группами'
    first = PAIR_RX.search(fragment)
    if not first or op['destination_times'] or len(op['destination_dates']) != 1:
        raise ValueError(error)
    prefix = fragment[:first.start()]
    prefix = old.DATE_RE.sub('', old.MONTH_RE.sub('', prefix))
    weekdays = '|'.join(word for forms in DAY_NAMES for word in forms)
    prefix = re.sub(r'\b(?:'+weekdays+r'|на|в|во|сегодня|завтра|послезавтра)\b', '', prefix, flags=re.I)
    if prefix.strip(' ,:-–—') or (op['type'] == 'transfer' and len(op['source_dates']) != 1):
        raise ValueError(error)
    remaining = fragment[first.start():].strip().rstrip('.!').strip()
    room = ROOMS.search(remaining)
    if op['rooms'] and not room:
        raise ValueError(error)
    if room:
        if room.end() != len(remaining) or len(op['rooms']) != 1:
            raise ValueError(error)
        remaining = remaining[:room.start()].rstrip(' ,.')
    arms = re.split(r'\s*(?:,|\s+и\s+)\s*', remaining)
    result = []
    seen = set()
    for index, arm in enumerate(arms):
        arm = re.sub(r'^на\s+', '', arm, flags=re.I)
        match = GROUP_SLOT.fullmatch(arm)
        if not match:
            raise ValueError(error)
        group = group_id(match['group'])
        if group not in op['groups'] and re.fullmatch(r'[А-ЯЁA-Z]{2,}', group):
            candidates = [name for name in op['groups'] if name.split('-', 1)[0] == group]
            if len(candidates) != 1:
                raise ValueError(error)
            group = candidates[0]
        if group in seen or group not in op['groups']:
            raise ValueError(error)
        seen.add(group)
        item = dict(op, groups=[group], destination_pairs=pair_numbers(arm))
        if room and index < len(arms) - 1:
            flag = 'Неясно, относится ли заключительная аудитория к этой группе'
            item.update(rooms=[], flags=[*op['flags'], flag], text_issues=[*op['text_issues'], flag])
        result.append(item)
    if seen != set(op['groups']):
        raise ValueError(error)
    return result


SUBJECT_ARM=re.compile(r'у\s+(?P<group>'+GROUP_ID+r')\s+по\s+дисциплине\s+[«"](?P<subject>[^»"]+)[»"]',re.I)
SUBJECT_ROW=re.compile(r'(?P<pair>'+PAIR+r')\s+пара\s+(?P<arms>.+)',re.I)
SUBJECT_MATCH=re.compile(r'\bперен[её]с\w*\s+со?\s+',re.I)
ROOM_BY_TEACHER=re.compile(r'(?:проф|доц)\.?\s+('+NAME+r')\s+в\s+ауд\.\s*(\d{3,5}[А-Яа-я]?)',re.I)

TRANSFER_MATRIX = re.compile(r'перен[её]с\w*\s+занятия\s+со?\s+(?P<from>[^:]+?)\s+на\s+(?P<to>[^:]+):\s*(?P<arms>.+)', re.I | re.S)
MATRIX_ARM = re.compile(
    r'(?:(?P<pair>'+PAIR+r')\s+пара\s*[-–—]\s*)?'
    r'(?P<kind>лекция|семинар|практика)(?:\s+с\s+(?P<group>'+GROUP_ID+r'))?\s+'
    r'(?P<teacher>'+NAMED_TEACHER+r')(?:\s+для\s+(?P<all>всех групп))?'
    r'(?:,\s*ауд\.\s*(?P<room>'+ROOM_NUMBER+r'))?[.!]?', re.I)


# Explicit two-group clauses may repeat the teacher and predicate, rather
# than using the compact "V pair for group A, VI pair for group B" syntax.
# Parse the complete statement before splitting so no group inherits a slot
# or a date from its neighbour. A final unqualified room remains ambiguous.
GROUP_APPOINTMENT_CONTRAST = re.compile(
    r'(?:в|во)\s+(?P<when>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s+'
    r'(?P<slots1>'+NAMED_SLOT+r')\s+пройдут\s+занятия\s+(?P<teacher1>'+NAMED_TEACHER+r')'
    r'\s+для\s+группы\s+(?P<group1>'+GROUP_ID+r'),\s*а\s+'
    r'(?P<slots2>'+NAMED_SLOT+r')\s+пройдут\s+занятия\s+(?P<teacher2>'+NAMED_TEACHER+r')'
    r'\s+для\s+группы\s+(?P<group2>'+GROUP_ID+r')', re.I)
GROUP_TRANSFER_CONTRAST = re.compile(
    r'занятия\s+(?P<teacher>'+NAMED_TEACHER+r')\s+перен[её]сен[оыа]\s+со?\s+'
    r'(?P<source>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s+на\s+'
    r'(?P<when1>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s+(?P<slots1>'+NAMED_SLOT+r')'
    r'\s+для\s+группы\s+(?P<group1>'+GROUP_ID+r'),\s*а\s+'
    r'(?P<kind2>семинары|лекции|занятия)\s+для\s+группы\s+(?P<group2>'+GROUP_ID+r')\s+на\s+'
    r'(?P<when2>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s+(?P<slots2>'+NAMED_SLOT+r')', re.I)
GROUP_CONTRAST_ROOM = re.compile(
    r'\.\s*(?P<common>для\s+обеих\s+групп\s+)?ауд\.\s*(?P<room>'+ROOM_NUMBER+r')[.!]?$', re.I)


def split_explicit_group_contrast(body, header, groups, stamp):
    if len(groups) != 2:
        return None
    text = body.strip()
    room = GROUP_CONTRAST_ROOM.search(text)
    core = (text[:room.start()] if room else text).rstrip('.!').strip()
    scheduled = GROUP_APPOINTMENT_CONTRAST.fullmatch(core)
    moved = GROUP_TRANSFER_CONTRAST.fullmatch(core)
    match = scheduled or moved
    if not match or {group_id(match['group1']), group_id(match['group2'])} != set(groups):
        return None
    result = []
    for i in ('1','2'):
        if scheduled:
            statement = f"в {match['when']} занятия {match['teacher'+i]} пройдут {match['slots'+i]}"
        else:
            kind = 'занятия' if i == '1' else match['kind2']
            statement = f"{kind} {match['teacher']} перенесены с {match['source']} на {match['when'+i]} {match['slots'+i]}"
        if room and room['common']:
            statement += ', ауд. '+room['room']
        try:
            op = parse_statement(statement, header, stamp)
        except ValueError:
            return None
        if not op['destination_date'] or not op['destination_pairs'] or len(op['teachers']) != 1:
            return None
        if op['type'] != ('scheduled' if scheduled else 'transfer') or (moved and not op['source_date']):
            return None
        if room and not room['common']:
            reason = 'Неясно, к какой группе относится заключительная аудитория '+room['room']
            op['flags'].append(reason)
            op['text_issues'].append(reason)
        result.append(dict(op,groups=[group_id(match['group'+i])],subgroup=None,text=body))
    return result


def split_transfer_matrix(body, header, groups, stamp):
    """Read an explicit numbered destination list without merging its group arms."""
    match = TRANSFER_MATRIX.fullmatch(body.strip())
    if not match or len(groups) < 2:
        return None
    if not all(slot_prefix(match[key]) and len(date_values(match[key], stamp)) == 1
               for key in ('from', 'to')):
        return None
    out = []
    pair = None
    for arm in match['arms'].split(';'):
        item = MATRIX_ARM.fullmatch(arm.strip())
        if not item or bool(item['group']) == bool(item['all']) or (not pair and not item['pair']):
            return None
        pair = item['pair'] or pair
        scope = [group_id(item['group'])] if item['group'] else groups
        if not set(scope).issubset(groups):
            return None
        kind = 'лекция' if item['kind'].casefold() == 'лекция' else 'практика'
        room = ', ауд. '+item['room'] if item['room'] else ''
        statement = (f"{kind} {item['teacher']} перенесена с {match['from']} "
                     f"на {match['to']}, {pair} пара{room}")
        op = parse_statement(statement, header, stamp)
        # A destination list alone cannot establish one source slot per arm.
        for key in ('flags', 'text_issues'):
            op[key].append('Требуется сверить исходные пары составного переноса')
        out.append(dict(op,groups=scope,subgroup=None,text=arm.strip()))
    return out


DATED_GROUP_TRANSFER = re.compile(
    r'занятия\s+(?P<first>'+NAMED_TEACHER+r')\s+и\s+(?P<second>'+NAMED_TEACHER+r')'
    r'\s+перен[её]сены\s+со?\s+(?P<source>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s*:\s*'
    r'(?P<arms>.+?)(?:\.\s+это\s+будут\s+зач[её]тные\s+занятия)?[.!]?', re.I)
DATED_GROUP_ARM = re.compile(
    r'для\s+группы\s+#?(?P<group>'+GROUP_ID+r')\s+(?:на|во?)\s+'
    r'(?P<date>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r')\s+пройдут\s+'
    r'на\s+(?P<pair1>'+PAIR+r')\s+паре\s+занятие\s+(?P<teacher1>'+NAMED_TEACHER+r')\s+и\s+'
    r'на\s+(?P<pair2>'+PAIR+r')\s+паре\s+занятие\s+(?P<teacher2>'+NAMED_TEACHER+r')', re.I)


def split_dated_group_transfers(body, header, groups, stamp):
    """Read each named teacher/slot under its own explicit group and date."""
    match = DATED_GROUP_TRANSFER.fullmatch(body.strip())
    if not match or len(groups) < 2:
        return None
    def surname(text):
        name = TEACHER.fullmatch(text)
        return name[1].casefold() if name else None
    expected = {surname(match['first']), surname(match['second'])}
    if None in expected or len(expected) != 2:
        return None
    seen = set()
    result = []
    for arm in match['arms'].split(';'):
        item = DATED_GROUP_ARM.fullmatch(arm.strip())
        if not item:
            return None
        group = group_id(item['group'])
        if group in seen or group not in groups:
            return None
        seen.add(group)
        teachers = [item['teacher1'], item['teacher2']]
        pairs = [pair_numbers(item[key]+' пара')[0] for key in ('pair1', 'pair2')]
        if {surname(t) for t in teachers} != expected or len(set(pairs)) != 2:
            return None
        for teacher, pair in zip(teachers, pairs):
            statement = (f"занятие {teacher} перенесено с {match['source']} "
                         f"на {item['date']}, {pair} пара")
            op = parse_statement(statement, header, stamp)
            if op['type'] != 'transfer' or not op['source_date'] or not op['destination_date']:
                return None
            result.append(dict(op, groups=[group], subgroup=None, text=arm.strip(), explicit_group_transfer=True))
    return result if seen == set(groups) else None


def split_subject_transfers(body, header, groups, subgroup, stamp):
    """Recognize a group/subject matrix without assigning teachers by guess."""
    if not SUBJECT_MATCH.search(body) or not SUBJECT_ARM.search(body) or ':' not in body:
        return []
    prefix,table=body.split(':',1)
    first_room=ROOM_BY_TEACHER.search(table)
    if first_room:
        room_text=table[first_room.start():].strip().rstrip('.')
        room_parts=[part.strip() for part in room_text.split(',')]
        if not all(ROOM_BY_TEACHER.fullmatch(part) for part in room_parts):
            return []
        room_evidence=[{'teacher':m[1],'room':m[2]} for m in ROOM_BY_TEACHER.finditer(room_text)]
        table=table[:first_room.start()]
    else:
        room_evidence=[]
    try:
        transfer=parse_statement(prefix,header,stamp)
    except ValueError:
        return []
    if (transfer['type']!='transfer' or not transfer['source_date'] or not transfer['destination_date']
            or transfer['destination_pairs'] or transfer['destination_times']):
        return []
    out=[]
    seen=set()
    for row in table.strip().rstrip('.').split(';'):
        m=SUBJECT_ROW.fullmatch(row.strip())
        if not m:
            return []
        pair=pair_numbers(m['pair']+' пара')[0]
        arms=re.split(r'\s+и\s+(?=у\s+)',m['arms'],flags=re.I)
        for arm in arms:
            detail=SUBJECT_ARM.fullmatch(arm.strip())
            if not detail:
                return []
            group=group_id(detail['group'])
            if group not in groups or (group,pair) in seen:
                return []
            seen.add((group,pair))
            flag='Преподаватель и аудитория не привязаны к дисциплине явно'
            flags=[f for f in transfer['flags'] if f!='Новый номер пары не указан']
            flags.append(flag)
            out.append(dict(transfer,groups=[group],subgroup=subgroup,text=body,teachers=[],rooms=[],
                            subject_evidence=[detail['subject']],destination_pairs=[pair],
                            room_by_teacher=room_evidence,flags=flags,
                            text_issues=[f for f in flags if f not in transfer['context_needed']]))
    return out


SUBGROUP_CLAUSE_CUT = re.compile(r',\s*(?:а|и)\s+(?=для\s+'+SUBGROUP_NUM+r')',re.I)
SUBGROUP_LABEL = re.compile(
    r'\b(\d+)(?:-й|-ой|-я|-ая)?\s+подгрупп[аыоеу](?:й)?\b|'
    r'\bподгрупп[аыоеу]\s*(?:(?:№|No)\s*)?(\d+)\b',re.I)
SUBGROUP_SLOT = re.compile(r'(?:на\s+)?'+PAIR_RX.pattern+r'\s+для\s+'+SUBGROUP_NUM+r'\b',re.I)
SUBGROUP_SLOT_CUT = re.compile(r',\s*(?:(?:а|и)\s+)?|\s+и\s+',re.I)
TRAILING_SUBGROUP_LOCATION = re.compile(
    r'\s*[.,:]?\s*(?:в\s+)?(?:ауд(?:\.|итории)?|каб\.|ад\.)\s*№?\s*'
    +ROOM_NUMBER+r'\s*[.!]?\s*$',re.I)


def shared_subgroup_slots(clause, stamp):
    """Split one dated lesson statement with separately named destination slots."""
    syntax=outside_quotes(clause)
    if CANCEL.search(syntax) or MOVE.search(syntax) or negative_scope(clause,'') or re.search(r'\b(?:вместо|только)\b',syntax,re.I):
        return None
    first=PAIR_RX.search(syntax)
    if not first:
        return None
    offset=first.start()
    leading_on=re.search(r'\bна\s*$',syntax[:offset],re.I)
    if leading_on:offset=leading_on.start()
    prefix=clause[:offset].rstrip()
    if (len(list(TEACHER.finditer(outside_quotes(prefix))))!=1
            or len(list(SCHEDULED.finditer(outside_quotes(prefix))))!=1
            or len(date_values(prefix,stamp))!=1 or time_values(prefix)
            or SUBGROUP_LABEL.search(outside_quotes(prefix)) or ROOMS.search(outside_quotes(prefix))):
        return None
    tail=clause[offset:].strip()
    location=TRAILING_SUBGROUP_LOCATION.search(tail)
    if location:
        tail=tail[:location.start()].rstrip()
    arms=[arm.strip() for arm in split_outside(SUBGROUP_SLOT_CUT,tail.rstrip('.!'))]
    if len(arms)<2 or not all(SUBGROUP_SLOT.fullmatch(arm) for arm in arms):
        return None
    ids=[next(x for x in SUBGROUP_LABEL.search(arm).groups() if x) for arm in arms]
    if len(set(ids))!=len(ids):
        return None
    issue='Неясно, к какой подгруппе относится заключительная аудитория' if location else None
    return [(prefix+' '+arm,issue) for arm in arms]


SUBGROUP_ADDITIONS = re.compile(
    r'(?P<transfers>.+?)\s+\+\s+доставлен[оыа]\s+заняти[ея]\s+(?P<additions>.+)', re.I)
TRANSFER_SUBGROUP_FIRST = re.compile(
    r'(?P<lesson>'+NAMED_LESSON+r')\s+для\s+'+SUBGROUP_NUM+r'\s+перенесен[оыа]\s+', re.I)


def split_transfers_with_additions(clause, stamp):
    match = SUBGROUP_ADDITIONS.fullmatch(outside_quotes(clause))
    if not match:
        return None
    transfers = list(split_outside(SUBGROUP_CLAUSE_CUT, match['transfers']))
    additions = list(split_outside(SUBGROUP_CLAUSE_CUT, match['additions']))
    first = TRANSFER_SUBGROUP_FIRST.match(transfers[0])
    if not first or len(transfers) < 2 or not additions:
        return None
    scoped_tail = re.compile(r'для\s+'+SUBGROUP_NUM+r'\s+со?\s+.+\s+на\s+.+', re.I)
    if not all(scoped_tail.fullmatch(arm.strip()) and len(date_values(arm, stamp)) == 2
               for arm in transfers[1:]):
        return None
    scoped_slot = re.compile(r'для\s+'+SUBGROUP_NUM+r'\s+на\s+'+PAIR+r'.+', re.I)
    if not all(scoped_slot.fullmatch(arm.strip()) and len(date_values(arm, stamp)) == 1
               and pair_numbers(arm) and len(list(ROOMS.finditer(arm))) == 1 for arm in additions):
        return None
    lesson = first['lesson']
    return [transfers[0], *[lesson+' перенесены '+arm for arm in transfers[1:]],
            *['назначены '+lesson+' '+arm for arm in additions]]


def destination_only_subgroups(clause, stamp):
    match = re.fullmatch(
        r'(?P<prefix>'+NAMED_LESSON+r'\s+перенесен[оыа]\s+на\s+'
        +WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r'),\s*(?P<arms>.+)', clause, re.I)
    if not match or len(date_values(match['prefix'], stamp)) != 1:
        return None
    arms = re.split(r',\s*', match['arms'].rstrip('.!'))
    pattern = re.compile(PAIR_RX.pattern+r'\s+с\s+'+SUBGROUP_NUM+r'\b', re.I)
    if len(arms) < 2 or not all(pattern.fullmatch(arm) for arm in arms):
        return None
    ids = [SUBGROUP_LABEL.search(arm)[1] for arm in arms]
    if len(set(ids)) != len(ids):
        return None
    return [(match['prefix']+' '+arm, None) for arm in arms]


REPEATED_SAME_DAY = re.compile(
    r'(?P<dates>'+NUMERIC_DATE+r'(?:\s*(?:,|\bи\b)\s*'+NUMERIC_DATE+r')+)'
    r'\s*(?P<rest>\(\s*'+WEEKDAY_WORD+r'\s*\)\s+'
    r'(?:(?:заняти[ея]|пары)\s+(?:'+NAMED_TEACHER+r'\s+)?пройд(?:ут|[её]т)'
    r'\s*(?:'+NAMED_TEACHER+r'\s+)?|назначены\s+занятия\s+'+NAMED_TEACHER+r'\s+)'
    r'\s*на\s+'+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?\s+пар(?:е|ах)\s*'
    r'\(\s*вместо\s+'+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?'
    r'(?:\s+пар(?:ы|ах))?\s*\)[.!]?)', re.I)


# A single named lesson followed by two independent, explicit date contrasts.
# Never let the later "с ... на ..." absorb the earlier "вместо" clause.
TWO_DATE_CONTRAST = re.compile(
    r'(?P<lesson>'+NAMED_LESSON+r')\s+перенесен[оыа]\s+вместо\s+'
    r'(?P<first>.+?),\s*а\s+со?\s+(?P<second>.+)', re.I)
EXPLICIT_DATE_ARM = re.compile(
    WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r'\s+на\s+'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+
    r',\s*'+PAIR_RX.pattern+r'(?:,\s*ауд\.\s*'+ROOM_NUMBER+r')?[.!]?', re.I)


def split_two_date_contrasts(clause, header, stamp):
    match = TWO_DATE_CONTRAST.fullmatch(clause)
    if not match:
        return None
    if not all(EXPLICIT_DATE_ARM.fullmatch(match[name]) for name in ('first','second')):
        return None
    result = []
    for name in ('first','second'):
        op = parse_statement(match['lesson']+' перенесены с '+match[name], header, stamp)
        if (op['type']!='transfer' or len(op['teachers'])!=1 or not op['source_date']
                or not op['destination_date'] or not op['destination_pairs']):
            return None
        result.append(op)
    if len({op['source_date'] for op in result})!=2 or len({op['destination_date'] for op in result})!=2:
        return None
    return result


def repeated_same_day_transfers(clause, header, stamp):
    """Expand a shared pair contrast, never zip different date lists."""
    match = REPEATED_SAME_DAY.fullmatch(clause)
    if not match or len(list(TEACHER.finditer(outside_quotes(clause)))) != 1:
        return None
    written_dates = re.findall(NUMERIC_DATE, match['dates'])
    days = date_values(match['dates'], stamp)
    if len(days) != len(written_dates):
        return None  # Repeated or conflicting date tokens stay in review.
    operations = []
    for token, day in zip(written_dates, days):
        op = parse_statement(token+' '+match['rest'], header, stamp)
        if (op['type'] != 'transfer' or op['source_date'] != day or op['destination_date'] != day
                or not op['source_pairs'] or len(op['source_pairs']) != len(op['destination_pairs'])):
            return None
        operations.append(op)
    return operations


def expand_clause(clause, stamp):
    try:
        destinations = destination_only_subgroups(clause, stamp)
        if destinations:
            return destinations
        compound = split_transfers_with_additions(clause, stamp)
        if compound:
            reason = 'Составные изменения подгрупп требуют сверки с Excel'
            return [(arm, reason) for arm in compound]
        # Independent assertions keep their own predicates and dates.
        arms=list(split_outside(SUBGROUP_CLAUSE_CUT,clause))
        if (len(arms)>1 and all(re.search(r'для\s+'+SUBGROUP_NUM,arm,re.I)
                               and date_values(arm,stamp)
                               and (CANCEL.search(arm) or MOVE.search(arm) or SCHEDULED.search(arm))
                               for arm in arms)):
            return [(arm,None) for arm in arms]
        slots=shared_subgroup_slots(clause,stamp)
        if slots:
            return slots
        return [(arm,None) for arm in split_restriction(clause,stamp)]
    except ValueError:
        # Keep malformed date evidence for ordinary per-clause review.
        return [(clause,None)]


RECURRING_DAYS = r'(?:понедельникам|вторникам|средам|четвергам|пятницам|субботам|воскресеньям)'
EXTENSION_WITH_CANCELLATION = re.compile(
    r'(?P<notice>(?:уточнены занятия по '+RECURRING_DAYS+r' и )?'
    r'продлены даты занятий (?P<teacher1>'+NAMED_TEACHER+r')\s+и\s+'
    r'(?P<teacher2>'+NAMED_TEACHER+r')\s+по '+RECURRING_DAYS+r')'
    r'\s*\(\s*их\s+занятий\s+(?P<when>[^()]+?)\s+не\s+будет\s*\)\s*[.!]?\s*$',re.I)


def lecture_transfer_with_practice(clause, header, stamp):
    match = re.fullmatch(
        r'(?P<lecture>.+),\s*а\s+практические\s+занятия\s+на\s+'
        r'(?P<when>'+WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r',\s*'+PAIR+
        r'(?:\s*[-–—]\s*'+PAIR+r')?\s+пары?)[.!]?', clause, re.I)
    if not match:
        return None
    lecture = parse_statement(match['lecture'], header, stamp)
    teachers = list(TEACHER.finditer(outside_quotes(match['lecture'])))
    if lecture['type'] != 'transfer' or lecture['kind'] != 'lecture' or len(teachers) != 1:
        return None
    practice = parse_statement(
        f"Практические занятия {teachers[0][0]} состоятся {match['when']}", '', stamp)
    if len(practice['destination_dates']) != 1:
        return None
    return [lecture, practice]


def appointment_with_cancellation(clause, header, stamp):
    """Keep a dated cancellation separate from the preceding appointment."""
    match = re.fullmatch(
        r'(?P<appointment>.+?)\.\s+(?P<when>В(?:о)?\s+'+WEEKDAY_WORD+
        r'\s+'+NUMERIC_DATE+r')\s+занятий\s+не\s+будет[.!]?', clause, re.I)
    if not match:
        match = re.fullmatch(r'(?P<appointment>.+?)\.\s+Не\s+будет\s+занятий\s+(?P<when>.+?)[.!]?', clause, re.I)
    if not match:
        return None
    if not slot_prefix(match['when']) or not date_values(match['when'], stamp):
        return None
    appointment = parse_statement(match['appointment'], header, stamp)
    teachers = list(TEACHER.finditer(outside_quotes(match['appointment'])))
    if (appointment['type'] != 'scheduled' or len(teachers) != 1
            or not appointment['destination_dates']):
        return None
    cancellation = parse_statement(
        f"{match['when']} занятий {teachers[0][0]} не будет", '', stamp)
    if not cancellation['source_dates']:
        return None
    if len(appointment['destination_dates']) == 1:
        return [appointment, cancellation]
    if appointment['destination_pairs'] or appointment['destination_times']:
        return None  # The dates may have different slots.
    appointments = []
    for when in appointment['destination_dates']:
        flags = [f for f in appointment['flags'] if f not in ('Несколько дат без однозначного назначения','Дата не указана')]
        flags.extend(weekday_conflicts(when, match['appointment'],
                                      shared_slot_weekdays(match['appointment'], stamp, appointment['destination_dates'])))
        appointments.append(dict(appointment, destination_date=when, destination_dates=[when], flags=flags,
                                 text_issues=[f for f in flags if f not in appointment['context_needed']]))
    return [*appointments, cancellation]


def recurring_cancellation(clause,header,stamp):
    """Separate an undated notice from a strictly scoped dated cancellation."""
    match=EXTENSION_WITH_CANCELLATION.fullmatch(outside_quotes(clause))
    if not match:
        return None
    when=match['when']
    if (len(date_values(when,stamp))!=1 or pair_numbers(when)
            or time_values(when) or not slot_prefix(when)):
        raise ValueError('Не подтверждены дата и преподаватели составной отмены')
    names=(match['teacher1'],match['teacher2'])
    if names[0].casefold()==names[1].casefold():
        raise ValueError('Не подтверждены дата и преподаватели составной отмены')
    cancellations=[parse_statement(f'занятий {name} {when} не будет',header,stamp) for name in names]
    if not all(op['type']=='cancel' and len(op['teachers'])==1 for op in cancellations):
        raise ValueError('Не подтверждены дата и преподаватели составной отмены')
    if cancellations[0]['teachers']==cancellations[1]['teachers']:
        raise ValueError('Не подтверждены дата и преподаватели составной отмены')
    for op in cancellations:
        op['verified_single_slot_required']=True
    reason='Продление объявлено без новых дат и пар; требуется отдельная сверка'
    notice=dict(type='notice',intent='undated_extension',teachers=[op['teachers'][0] for op in cancellations],
                rooms=[],kind=None,source_date=None,source_dates=[],source_pairs=[],source_times=[],
                destination_date=None,destination_dates=[],destination_pairs=[],destination_times=[],
                flags=[reason],text_issues=[reason],context_needed=[])
    return [notice,*cancellations]


RESPECTIVE_ROOMS = re.compile(
    r'заняти[ея]\s+(?P<first>'+NAMED_TEACHER+r')\s+и\s+(?P<second>'+NAMED_TEACHER+r')\s+'
    r'(?P<move>перен[её]с\w*\s+со?\s+[^,]+?)\s*,\s*ауд\.\s*'
    r'(?P<room1>'+ROOM_NUMBER+r')\s+и\s+(?P<room2>'+ROOM_NUMBER+r')\s+соответственно[.!]?$',re.I)


def split_respective_rooms(clause, header, stamp):
    match = RESPECTIVE_ROOMS.fullmatch(outside_quotes(clause))
    if not match:
        return None
    result = []
    for teacher, room in ((match['first'], match['room1']), (match['second'], match['room2'])):
        op = parse_statement(f"занятия {teacher} {match['move']}, ауд. {room}", header, stamp)
        if (op['type'] != 'transfer' or len(op['teachers']) != 1
                or len(op['source_dates']) != 1 or len(op['destination_dates']) != 1):
            return None
        flag = 'Требуется сверить исходные и новые пары каждого преподавателя'
        op['flags'].append(flag)
        op['text_issues'].append(flag)
        result.append(op)
    return result if result[0]['teachers'] != result[1]['teachers'] else None


PARALLEL_ROOM_APPOINTMENTS = re.compile(
    r'(?:занятия\s+)?(?P<when>\d{1,2}\.\d{1,2}(?:\.\d{4})?)\s+занятия\s+'
    r'(?P<first>'+NAMED_TEACHER+r')\s+и\s+(?P<second>'+NAMED_TEACHER+r')\s+'
    +SLOT_PREDICATE+r'\s+(?P<parallel>'+NAMED_SLOT+r')\s*'
    r'\(ауд\.\s*(?P<room1>'+ROOM_NUMBER+r')\s+и\s+(?P<room2>'+ROOM_NUMBER+r')\s+соответственно\),\s*'
    r'а\s+занятия\s+(?P<third>'+NAMED_TEACHER+r')\s+'+SLOT_PREDICATE+r'\s+'
    r'(?P<separate>'+NAMED_SLOT+r')\s*\(ауд\.\s*(?P<room3>'+ROOM_NUMBER+r')\)[.!]?',re.I)


def split_parallel_room_appointments(clause, header, stamp):
    match = PARALLEL_ROOM_APPOINTMENTS.fullmatch(outside_quotes(clause))
    if not match or len(pair_numbers(match['parallel'])) != 1:
        return None
    appointments = (('first', 'parallel', 'room1'), ('second', 'parallel', 'room2'),
                    ('third', 'separate', 'room3'))
    result = []
    for teacher, slots, room in appointments:
        statement = f"{match['when']} занятия {match[teacher]} пройдут {match[slots]}, ауд. {match[room]}"
        op = parse_statement(statement, header, stamp)
        if op['type'] != 'scheduled' or len(op['teachers']) != 1:
            return None
        reason = 'Распределение параллельных занятий по подгруппам требует сверки'
        op['flags'].append(reason)
        op['text_issues'].append(reason)
        result.append(op)
    return result


# A common date and range precede separately named teachers and rooms.
# The text does not allocate individual pairs or subgroups. Preserve each
# explicit association, but leave the allocation to a verified timetable.
SHARED_ROOM_LIST = re.compile(
    r'(?P<when>.+?)\s+занятия\s+'+SLOT_PREDICATE+r'\s+(?P<slots>'+NAMED_SLOT+r')\s*:\s*(?P<arms>.+)', re.I)
SHARED_ROOM_ARM = re.compile(
    r'(?P<teacher>'+NAMED_TEACHER+r')\s+'+ROOM_LOCATION+r'(?P<room>'+ROOM_NUMBER+r')[.!]?', re.I)


# Both teachers have their own explicitly ordered slot; the phrase "в своих
# аудиториях" is not a new room assignment. A missing date stays missing.
RESPECTIVE_TEACHER_SLOTS = re.compile(
    r'занятия\s+(?P<teacher1>'+NAMED_TEACHER+r')\s+и\s+(?P<teacher2>'+NAMED_TEACHER+r')\s+'
    r'пройдут\s+на\s+(?P<pair1>'+PAIR+r')\s+и\s+(?P<pair2>'+PAIR+r')\s+парах\s+соответственно'
    r'\s+в\s+своих\s+аудиториях[.!]?', re.I)


def split_respective_teacher_slots(clause, header, stamp):
    match = RESPECTIVE_TEACHER_SLOTS.fullmatch(clause)
    if not match or match['pair1'] == match['pair2']:
        return None
    result = []
    for i in ('1','2'):
        op = parse_statement(f"занятия {match['teacher'+i]} пройдут на {match['pair'+i]} паре", header, stamp)
        if op['type'] != 'scheduled' or len(op['teachers']) != 1:
            return None
        result.append(op)
    return result if result[0]['teachers'] != result[1]['teachers'] else None


# One explicit common room for a named teacher on a finite date list.
# Full-match the grammar: no exceptions, recurring semesters, or speculative
# dates can be silently expanded. Each individual date is still validated.
FINITE_ROOM_DATES = re.compile(
    r'занятия\s+(?P<teacher>'+NAMED_TEACHER+r')\s+(?:в|во)\s+(?P<weekday>'+WEEKDAY_WORD+r')\s+'
    r'(?P<dates>'+NUMERIC_DATE+r'(?:\s*(?:,|\bи\b)\s*'+NUMERIC_DATE+r')+)\s+'
    r'пройдут\s+'+ROOM_LOCATION+r'(?P<room>'+ROOM_NUMBER+r')[.!]?', re.I)


def split_finite_room_dates(clause, header, stamp):
    match = FINITE_ROOM_DATES.fullmatch(clause)
    if not match:
        return None
    parts = re.split(r'\s*(?:,|\bи\b)\s*', match['dates'])
    result = []
    for part in parts:
        try:
            op = parse_statement(f"занятия {match['teacher']} в {match['weekday']} {part} пройдут в ауд. {match['room']}", header, stamp)
        except ValueError:
            return None
        if op['type'] != 'room' or not op['source_date'] or len(op['teachers']) != 1:
            return None
        result.append(op)
    return result if len({op['source_date'] for op in result}) == len(parts) else None


def split_shared_room_list(clause, header, stamp):
    match = SHARED_ROOM_LIST.fullmatch(clause)
    if not match or not slot_prefix(match['when'].translate(str.maketrans('()', '  '))):
        # "в этот четверг" is another explicit date qualifier.
        if not match or not slot_prefix(re.sub(r'\b(?:этот|эту)\b', '', match['when'], flags=re.I)):
            return None
    if len(date_values(match['when'], stamp)) != 1:
        return None
    arms = [SHARED_ROOM_ARM.fullmatch(x.strip()) for x in match['arms'].split(',')]
    if len(arms) < 2 or not all(arms):
        return None
    result = []
    for arm in arms:
        op = parse_statement(f"{match['when']} занятия {arm['teacher']} пройдут {match['slots']} в ауд. {arm['room']}", header, stamp)
        if op['type'] != 'scheduled' or len(op['teachers']) != 1 or not op['destination_date']:
            return None
        reason = 'Общий диапазон пар: распределение занятий между преподавателями и группами требует сверки'
        op['flags'].append(reason)
        op['text_issues'].append(reason)
        result.append(op)
    return result if len({tuple(op['teachers']) for op in result}) == len(result) else None


EXAM_MOVED_LIST = re.compile(
    r'экзамены\s+у\s+(?P<sub>\d+)\s*п/г\s+перенесены\s*:\s*(?P<arms>.+)', re.I)
EXAM_MOVED_ARM = re.compile(
    r'(?P<teacher>'+NAMED_TEACHER+r')\s+будет\s+принимать\s+(?P<when>.+?)\s+с\s+'
    r'(?P<hour>[01]?\d|2[0-3])[:.](?P<minute>[0-5]\d)\s+'+ROOM_LOCATION+
    r'(?P<room>'+ROOM_NUMBER+r')[.!]?', re.I)


def split_exam_moved_list(clause, header, stamp):
    match = EXAM_MOVED_LIST.fullmatch(clause)
    if not match:
        return None
    arms = [EXAM_MOVED_ARM.fullmatch(x.strip()) for x in re.split(r',\s*а\s+', match['arms'], flags=re.I)]
    if not all(arms):
        return None
    result = []
    for arm in arms:
        if not slot_prefix(arm['when']) or len(date_values(arm['when'], stamp)) != 1:
            return None
        op = parse_statement(f"экзамен {arm['teacher']} пройдёт {arm['when']} с {arm['hour']}:{arm['minute']}", header, stamp)
        if not op['destination_date'] or len(op['teachers']) != 1:
            return None
        op['type'] = 'transfer'
        op['rooms'] = [arm['room']]
        op['flags'] = [f for f in op['flags'] if f not in op['context_needed']] + [
            'Исходная дата не указана', 'Исходный номер пары не указан',
            'Исходная дата экзамена и принадлежность подгруппе требуют сверки']
        op['context_needed'] = ['Исходный номер пары не указан']
        op['text_issues'] = [f for f in op['flags'] if f not in op['context_needed']]
        op['subgroup'] = 'подгруппа '+match['sub']
        result.append(op)
    return result if len({tuple(op['teachers']) for op in result}) == len(result) else None


EXPLICIT_TRANSFER_SUBJECT = r'(?:заняти[ея]|лекци[яи]|практик[аи]|семинар)\s+'+NAMED_TEACHER
COMMON_TRANSFER = re.compile(EXPLICIT_TRANSFER_SUBJECT+r'\s+перенесен[оыа]\s+[^#]+', re.I)
SPECIFIC_TRANSFER = re.compile(
    r'(?P<lesson>'+EXPLICIT_TRANSFER_SUBJECT+r')\s+у\s+группы\s+#(?P<group>'+GROUP_ID+r')'
    r'\s+(?P<move>перенесен[оыа]\s+[^#]+)', re.I)


def split_tagged_transfer(block, stamp):
    if block.scope_issue != SCOPE_UNCLEAR:
        return []
    labels = list(QUALIFIED_TAG.finditer(block.group_text))
    groups = [group_id(label['id']) for label in labels]
    if len(groups) < 2 or set(groups) != set(block.groups) or any(label['sub'] for label in labels):
        return []
    if re.search(r'\bподгрупп\w*\b', block.body, re.I):
        return []
    parts = [p.strip() for p in split_outside(SENTENCE, block.body)]
    if len(parts) != 2 or not COMMON_TRANSFER.fullmatch(parts[0]):
        return []
    specific = SPECIFIC_TRANSFER.fullmatch(parts[1])
    if not specific or (group := group_id(specific['group'])) not in groups:
        return []
    statements = (parts[0], specific['lesson']+' '+specific['move'])
    try:
        operations = [parse_statement(part, block.header, stamp) for part in statements]
    except ValueError:
        return []
    if not all(op['type'] == 'transfer' and len(op['teachers']) == 1
               and len(op['source_dates']) == len(op['destination_dates']) == 1 for op in operations):
        return []
    reason = 'Границы общего переноса и отдельного переноса требуют сверки с Excel'
    for op, scope, statement in zip(operations, (groups, [group]), parts):
        op.update(groups=scope, subgroup=None, text=statement, evidence=block.evidence(statement))
        op['flags'].append(reason)
        op['text_issues'].append(reason)
    return operations


def common_lecture_and_group_practice(block, stamp):
    """Keep a shared lecture and explicitly scoped practices in separate operations."""
    if block.scope_issue or block.subgroup or len(block.groups) < 2:
        return None
    arms = list(split_outside(re.compile(r',\s*(?=практическ(?:ое|ие)\s+заняти[ея]\b)', re.I), block.body))
    if len(arms) < 3:
        return None
    when = WEEKDAY_WORD+r'\s+'+NUMERIC_DATE
    common = re.fullmatch(
        r'(?P<lesson>лекции\s+'+NAMED_TEACHER+r')\s+перенесены\s+со?\s+'
        r'(?P<source>'+when+r')\s+(?:в|на)\s+(?P<destination>'+when+r')\s+на\s+'
        r'(?P<pairs>'+PAIR_RX.pattern+r')', arms[0], re.I)
    if not common:
        return None
    statement = f"{common['lesson']} перенесены с {common['source']} на {common['destination']}, {common['pairs']}"
    shared = parse_statement(statement, block.header, stamp)
    result = [dict(shared,groups=list(block.groups),subgroup=None,text=arms[0],evidence=block.evidence(arms[0]))]
    seen = set()
    pattern = re.compile(
        r'(?P<lesson>практическ(?:ое|ие)\s+заняти[ея]\s+'+NAMED_TEACHER+r')\s+для\s+группы\s+'
        r'(?P<group>'+GROUP_ID+r')\s+(?P<move>перенесен[оыа]\s+со?\s+'+when+r'\s+на\s+'+when+r'\s+.+)', re.I)
    for arm in arms[1:]:
        match = pattern.fullmatch(arm)
        if not match:
            return None
        group = group_id(match['group'])
        if group not in block.groups or group in seen:
            return None
        seen.add(group)
        op = parse_statement(match['lesson']+' '+match['move'], block.header, stamp)
        if op['type'] != 'transfer' or len(op['source_dates']) != 1 or len(op['destination_dates']) != 1 or not op['destination_pairs']:
            return None
        result.append(dict(op,groups=[group],subgroup=None,text=arm,evidence=block.evidence(arm)))
    return result if seen == set(block.groups) else None


RELATIVE_EDIT_DAY = re.compile(
    r'\b(?:сегодня(?:шн[а-яё]*)?|завтра(?:шн[а-яё]*)?|послезавтра|сейчас\s+заняти[ея])\b', re.I)


def relative_edit_ambiguous(post):
    edited = post.get('edited')
    if not edited:
        return False
    original_day = datetime.fromtimestamp(post['date'], old.TZ).date()
    edited_day = datetime.fromtimestamp(edited, old.TZ).date()
    if original_day == edited_day:
        return False
    syntax = outside_quotes(post.get('text', ''))
    if RELATIVE_EDIT_DAY.search(syntax):
        return True
    for match in THIS_WEEKDAY.finditer(syntax):
        weekday = WEEKDAY_INDEX[match['weekday'].casefold()]
        original_delta = weekday - original_day.weekday()
        edited_delta = weekday - edited_day.weekday()
        if (min(original_delta, edited_delta) < 0 or
                original_day + timedelta(days=original_delta) != edited_day + timedelta(days=edited_delta)):
            return True
    return False



# Explicit dated compensation rows in the 2022–2023 archive. A heading
# establishes the teacher; each subsequent row supplies its own dates and slots.
ARCHIVE_TEACHER = (r'(?:'+RANK+r'|преп\.)\s*(?:[А-ЯЁ]\.\s*){0,2}'+NAME+
                   r'(?:\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.?)?')
ARCHIVE_TAB = r'(?:\s*\(\s*вкладк[аи]\s+[\w\s.-]+\))?'
APPOINTMENT_HEADER = re.compile(
    r'(?:назначен[оыа]|добавлен[оыа]|поставлен[оыа]|проставлен[оыа])\s+'
    r'компенсационн(?:ые|ое)\s+заняти[ея]\s+(?:у\s+)?(?P<teacher>'+ARCHIVE_TEACHER+r')'
    +ARCHIVE_TAB+r'\s*[.:]?$',re.I)
ARCHIVE_DAY = r'(?:'+WEEKDAY_WORD+r')'
ARCHIVE_DATE_LIST = NUMERIC_DATE+r'(?:\s*(?:,|\bи\b)\s*'+NUMERIC_DATE+r')*'
ARCHIVE_SLOT = PAIR+r'(?:\s*(?:[-–—]|,|\bи\b)\s*'+PAIR+r')*'
APPOINTMENT_ROW = re.compile(
    r'^\s*[-–—]?\s*(?:\((?P<kind>лк\.|пр\.)\)\s*)?(?:(?:в|во)\s+'+ARCHIVE_DAY+r'\s+)?'
    r'(?P<dates>'+ARCHIVE_DATE_LIST+r')(?:\s*\(\s*'+ARCHIVE_DAY+r'\s*\))?'
    r'\s*[.,:]?\s*(?:на\s+)?(?P<slots>'+ARCHIVE_SLOT+r')\s+пар(?:а|ы|е|ах|у)\s*'
    r'(?:[.,]\s*|\s+)?(?P<location>(?:в\s+)?ауд\.\s*(?:'+ROOM_NUMBER+r'|кафе|коворк(?:инг)?)|(?:MS\s+)?Teams)?'
    +ARCHIVE_TAB+r'\s*[.!]?$',re.I)
ARCHIVE_ADDITION = re.compile(
    r'(?:назначен[оыа]|добавлен[оыа]|поставлен[оыа]|проставлен[оыа]|доставлен[оыа])\s+'
    r'компенсационн(?:ые|ое)\s+заняти[ея]\s+(?:у\s+)?(?P<teacher>'+ARCHIVE_TEACHER+r')\s*[:,]?\s*(?P<when>.+)',re.I)
ARCHIVE_RECURRING = re.compile(r'\bпо\s+('+RECURRING_DAYS+r')\b(?:\s+(над|под)\s+чертой)?',re.I)



ARCHIVE_WHEN = (r'(?:(?:(?:в|во)\s+)?(?:'+ARCHIVE_DAY+r'\s+)?'+ARCHIVE_DATE_LIST+
                r'|(?:сегодня|завтра|послезавтра)(?:,?\s+'+NUMERIC_DATE+r')?'
                r'|по\s+'+RECURRING_DAYS+r'(?:\s+(?:над|под)\s+чертой)?)')
ARCHIVE_MODE_VALUE = r'(?P<mode>очно|(?:в\s+)?(?:MS\s+)?Teams|в\s+дистанте|в\s+дистанционном\s+формате|дистанционно|онлайн)'
ARCHIVE_MODE_LESSON = r'(?:(?P<all>все)\s+)?(?:занятия|пары|лекции)(?:\s+(?P<teacher>'+ARCHIVE_TEACHER+r'))?'
ARCHIVE_MODE_PRED = r'(?:пройдут|будут\s+проходить|будут|проходят|переводятся)'
ARCHIVE_MODE_PATTERNS = tuple(re.compile(p+r'\s*[.!]?$',re.I) for p in (
    r'(?P<when>'+ARCHIVE_WHEN+r')\s+'+ARCHIVE_MODE_LESSON+r'\s+'+ARCHIVE_MODE_PRED+r'\s+'+ARCHIVE_MODE_VALUE,
    ARCHIVE_MODE_LESSON+r'\s+(?P<when>'+ARCHIVE_WHEN+r')\s+'+ARCHIVE_MODE_PRED+r'\s+'+ARCHIVE_MODE_VALUE,
    r'(?P<when>'+ARCHIVE_WHEN+r')\s+'+ARCHIVE_MODE_LESSON+r'\s+'+ARCHIVE_MODE_VALUE,
))


def archive_review_operation(typ, *, teacher=None):
    names=[m[1] for m in TEACHER.finditer(teacher or '')]
    if teacher and not names:
        m=re.fullmatch(r'преп\.\s*(?:[А-ЯЁ]\.\s*){0,2}('+NAME+r')(?:\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.?)?',teacher,re.I)
        if m:names=[m[1]]
    return dict(type=typ,teachers=names,teacher_evidence=[teacher] if teacher else [],rooms=[],kind=None,
                subject_evidence=[],source_date=None,source_dates=[],source_pairs=[],source_times=[],
                destination_date=None,destination_dates=[],destination_pairs=[],destination_times=[],
                flags=[],text_issues=[],context_needed=[])


def archive_mode(text,stamp):
    for pat in ARCHIVE_MODE_PATTERNS:
        m=pat.fullmatch(text)
        if not m:continue
        when=m['when']; rec=ARCHIVE_RECURRING.fullmatch(when)
        dates=date_values(when,stamp)
        if not dates and not rec:continue
        op=archive_review_operation('mode_change',teacher=m['teacher'])
        op['mode']='in_person' if m['mode'].lower()=='очно' else 'remote'
        op['mode_evidence']=m['mode']
        op['all_day']=bool(m['all'])
        if dates:
            op['source_dates']=dates;op['source_date']=dates[0] if len(dates)==1 else None
            op['flags'].extend(f for d in dates for f in weekday_conflicts(d,when,None))
        if rec:op['recurrence']={'weekday':rec[1].lower(),'week_parity':(rec[2] or '').lower() or None}
        op['flags'].append('Изменение формата обучения требует сверки с Excel')
        op['text_issues']=op['flags'][:]
        return op
    return None

def archive_appointment_row(text, header, stamp, teacher):
    m=APPOINTMENT_ROW.fullmatch(text)
    if not m:return None
    days=date_values(m['dates'],stamp)
    slots=pair_numbers(m['slots']+' пары')
    if not days or not slots:return None
    op=parse_statement('Назначены компенсационные занятия '+teacher+' '+m['dates']+' на '+m['slots']+' парах '+(m['location'] or ''),header,stamp)
    # Validate the weekday written in the row, not only the normalized sentence.
    op['flags'].extend(f for d in days for f in weekday_conflicts(d,text,shared_slot_weekdays(text,stamp,days)))
    op['teacher_evidence']=[teacher]
    op['teachers']=archive_review_operation('scheduled',teacher=teacher)['teachers']
    op['kind']={'лк.':'lecture','пр.':'practice'}.get((m['kind'] or '').lower())
    op['destination_assignments']=[{'date':day,'pairs':slots} for day in days]
    if m['location'] and not op['rooms']:
        op['location_evidence']=m['location']
        if 'teams' in m['location'].lower():op['mode']='remote'
    op['text_issues']=[f for f in op['flags'] if f not in op['context_needed']]
    return op


def archive_addition(text,header,stamp):
    m=ARCHIVE_ADDITION.fullmatch(text)
    if not m:return None
    when=m['when']; rec=ARCHIVE_RECURRING.fullmatch(when.rstrip(' .!'))
    if not rec and not date_values(when,stamp):return None
    # Do not let a loosely matched addition absorb multiple distinct actions.
    if re.search(r'\b(?:вместо|кроме|если|перен[её]с|отмен|а\s+для)\b|#|;',when,re.I):return None
    if not rec:
        allowed=ROOMS.sub(' ',when)
        allowed=PAIR_RX.sub(' ',allowed)
        allowed=old.DATE_RE.sub(' ',allowed);allowed=old.MONTH_RE.sub(' ',allowed)
        allowed=CLOCK.sub(' ',allowed)
        allowed=re.sub(r'\b(?:'+ARCHIVE_DAY+r'|в|во|на|и|по|пары|пару|парах)\b',' ',allowed,flags=re.I)
        if allowed.strip(' .,:;()–—-'):return None
    op=(parse_statement('Назначены компенсационные занятия '+m['teacher']+' '+when,header,stamp) if not rec
        else archive_review_operation('scheduled', teacher=m['teacher']))
    if rec:
        op['recurrence']={'weekday':rec[1].lower(),'week_parity':(rec[2] or '').lower() or None}
        op['flags'].append('Не указаны конкретные даты и пары повторяющихся занятий')
    op['teacher_evidence']=[m['teacher']]
    op['teachers']=archive_review_operation('scheduled',teacher=m['teacher'])['teachers']
    op['text_issues']=[f for f in op['flags'] if f not in op['context_needed']]
    return op

# Keep split assignments evidence-only. A partially read arm must never
# become a transfer for the entire cohort.
_SHORT_SUB = re.compile(r'\b\d+\s*п\s*/\s*г\b', re.I)
_SUB_ARM = re.compile(r'('+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?)\s+пар(?:ы|а|е|у)?'
                      r'\s+с\s+([1-9]\d?)\s*п\s*/\s*г', re.I)
_PRACTICE_ARM = re.compile(
    r'практическое занятие для группы ('+GROUP_ID+r') (с(?:о)? [а-яё]+ '+NUMERIC_DATE+
    r' '+PAIR+r'(?:-й)? пары на [а-яё]+ '+NUMERIC_DATE+r' '+PAIR+r'(?:-й)? парой)', re.I)


def split_scoped_move(block, stamp):
    body = block.body
    groups = list(block.groups)
    if block.scope_issue or block.subgroup:
        return None
    rows = []
    if _SHORT_SUB.search(body) and MOVE.search(body):
        stem, sep, arms = body.partition(':')
        if not sep or not re.fullmatch(r'заняти[ея] '+NAMED_TEACHER+r' перенесен[оы] с(?:о)? '
                                      r'[а-яё]+ '+NUMERIC_DATE+r' на [а-яё]+ '+NUMERIC_DATE, stem, re.I):
            return None
        seen = set()
        for arm in re.split(r'\s*[,;]\s*', arms.strip().rstrip('.')):
            m = _SUB_ARM.fullmatch(arm)
            if not m or m[2] in seen:
                return None
            seen.add(m[2])
            rows.append((groups, 'подгруппа '+m[2], stem+', '+m[1]+' пары'))
    elif body.casefold().startswith('перенесены практическое занятие для группы '):
        m = re.fullmatch(r'перенесены (.+)\.\s+ауд\. (\d{3,5})\.?', body, re.I)
        if not m:
            return None
        for arm in re.split(r',\s+а\s+', m[1], flags=re.I):
            part = _PRACTICE_ARM.fullmatch(arm)
            if not part:
                return None
            rows.append(([group_id(part[1])], None,
                         'Практическое занятие перенесено '+part[2]+', ауд. '+m[2]))
        if sorted(row[0][0] for row in rows) != sorted(groups):
            return None
    if len(rows) < 2:
        return None
    result = []
    for scope, sub, clause in rows:
        op = parse_statement(clause, block.header, stamp)
        if op['type'] != 'transfer' or not op['destination_pairs']:
            return None
        reason = 'Раздельный перенос по группам требует сверки'
        op['flags'].append(reason)
        op['text_issues'].append(reason)
        result.append(dict(op, groups=scope, subgroup=sub, text=body, evidence=block.evidence(body)))
    return result


# Whole clauses only. The new evidence must never unlock the calendar resolver.
COMPOUND_REVIEW = 'Составное объявление требует независимой сверки с Excel'
_RANKED = RANK + r'\s*(?:[А-ЯЁ]\.\s*){0,2}' + NAME
_SLOTS = PAIR + r'(?:\s*[-–—]\s*' + PAIR + r')?'
_ARM = rf'на ({_SLOTS}) пар(?:е|ах) в ауд\.\s*(\d{{3,5}})'
_PARALLEL = re.compile(
    rf'во? {WEEKDAY_WORD} ({NUMERIC_DATE}) {_ARM} пройд(?:ут|[её]т) заняти[ея] ({_RANKED}),'
    rf' а {_ARM} (?:пройд(?:ут|[её]т) )?заняти[ея] ({_RANKED})\.?', re.I)
_REMOVED_ADDED = re.compile(
    rf'убраны занятия ({_RANKED}) с {WEEKDAY_WORD} ({NUMERIC_DATE}) и добавлены во? '
    rf'{WEEKDAY_WORD} ({NUMERIC_DATE}(?: и {NUMERIC_DATE})*)\.?', re.I)
_TWO_MOVES = re.compile(
    rf'занятия ({_RANKED}) перенесены со? {WEEKDAY_WORD} ({NUMERIC_DATE}) на {WEEKDAY_WORD} '
    rf'({NUMERIC_DATE}), ({_SLOTS}) пары, ауд\.\s*(\d{{3,5}})\. а занятия со? '
    rf'[а-яё]{{4,14}} ({NUMERIC_DATE}) перенесены на {WEEKDAY_WORD} ({NUMERIC_DATE}), '
    rf'({_SLOTS}) пары, ауд\.\s*(\d{{3,5}})\.?', re.I)
_SUB_ORDER = re.compile(
    rf'перенес[её]нные ранее занятия ({_RANKED}) во? {WEEKDAY_WORD} ({NUMERIC_DATE}) '
    rf'пройдут в другой последовательности: ({_SLOTS}) пары (\d)-я подгруппа и '
    rf'({_SLOTS}) пары (\d)-я подгруппа\. у (\d)-й подгруппы {_ARM} пройдут '
    rf'компенсационные занятия ({_RANKED})\.?', re.I)


def compound_evidence(body, stamp, sub):
    def row(kind, teacher, source='', destination='', slots='', room='', subgroup=sub):
        op = archive_review_operation(kind, teacher=teacher)
        for side, fragment in [('source', source), ('destination', destination)]:
            days = date_values(fragment, stamp)
            op[side + '_dates'] = days
            op[side + '_date'] = days[0] if len(days) == 1 else None
        op.update(destination_pairs=pair_numbers(slots + ' пары') if slots else [],
                  rooms=[room] if room else [], subgroup=subgroup,
                  flags=[COMPOUND_REVIEW], text_issues=[COMPOUND_REVIEW])
        return op

    if m := re.fullmatch(
            rf'(?:(завтрашн(?:ие|ее)|сегодняшн(?:ие|ее)) )?(?:заняти[ея]|зач[её]т|экзамен|пара) '
            rf'({_RANKED}) перенес[её]н[аыо]? на (?:{WEEKDAY_WORD} )?({NUMERIC_DATE})\.?', body, re.I):
        try:
            parse_statement(body, '', stamp)
        except ValueError:
            pass
        else:
            return None  # Preserve earlier successful resolutions.
        anchor = ('завтра' if m[1].lower().startswith('завтра') else 'сегодня') if m[1] else ''
        return [row('transfer', m[2], anchor, m[3])]
    if m := re.fullmatch(
            rf'({NUMERIC_DATE}) \({WEEKDAY_WORD}\) (?:пара|заняти[ея]) ({_RANKED}) '
            r'перенес[её]н[аыо]?\. о дате переноса сообщим позже\.?', body, re.I):
        return [row('pending', m[2], m[1])]
    if m := re.fullmatch(
            rf'(?:компенсационные )?занятия ({_RANKED}) пройдут во? {WEEKDAY_WORD} '
            rf'({NUMERIC_DATE}), ({_SLOTS}) пары, ауд\.\s*(\d{{3,5}})\. во? {WEEKDAY_WORD} '
            rf'({NUMERIC_DATE}) (?:практ\.|практического|лекционного) занятия не будет[.!]?', body, re.I):
        return [row('scheduled', m[1], '', m[2], m[3], m[4]), row('cancel', None, m[5])]
    if not sub and (m := re.fullmatch(
            rf'во? {WEEKDAY_WORD} ({NUMERIC_DATE}) на ({_SLOTS}) пар(?:е|ах) пройдут занятия '
            rf'({_RANKED}) для ([1-9])\s*п/г в ауд\.\s*(\d{{3,5}}), а на ({_SLOTS}) '
            rf'пар(?:ах|е) занятия ({_RANKED})\.?', body, re.I)):
        return [row('scheduled', m[3], '', m[1], m[2], m[5], 'подгруппа ' + m[4]),
                row('scheduled', m[7], '', m[1], m[6])]
    if m := _PARALLEL.fullmatch(body):
        return [row('scheduled', m[i+2], '', m[1], m[i], m[i+1]) for i in (2, 5)]
    if m := _REMOVED_ADDED.fullmatch(body):
        return [row('cancel', m[1], m[2]), row('scheduled', m[1], '', m[3])]
    if m := _TWO_MOVES.fullmatch(body):
        # The second sentence omits the teacher. Do not copy one across.
        return [row('transfer', m[1], *m.groups()[1:5]), row('transfer', None, *m.groups()[5:])]
    if not sub and (m := _SUB_ORDER.fullmatch(body)):
        if m[4] == m[6] or m[7] not in (m[4], m[6]) or '0' in (m[4], m[6]):
            return None
        return [row('scheduled', m[1], '', m[2], m[i], subgroup='подгруппа ' + m[i+1])
                for i in (3, 5)] + [row('scheduled', m[10], '', m[2], m[8], m[9], 'подгруппа ' + m[7])]
    return None


def _parse_post(post, *, extended=False) -> ParsedPost:
    operations=[];unparsed=[]
    table = None
    appointment = None
    def incomplete_table(pending):
        prior, _, has_rows, _ = pending
        if not has_rows:
            unparsed.append(dict(groups=list(prior.groups), text=prior.body,
                                 reason='Заголовок таблицы без однозначно привязанных строк',
                                 evidence=prior.evidence(prior.body)))
    for block in blocks(normalize(post.get('text','')), extended=extended):
        groups,sub,header,body=list(block.groups),block.subgroup,block.header,block.body
        if extended:
            h=APPOINTMENT_HEADER.fullmatch(body) if not block.scope_issue else None
            if h:
                if appointment and not appointment[2]:
                    prior=appointment[0]
                    unparsed.append(dict(groups=list(prior.groups),text=prior.body,reason='Заголовок компенсаций без строк',evidence=prior.evidence(prior.body)))
                appointment=(block,h['teacher'],False)
                continue
            if appointment:
                prior,teacher,has_rows=appointment
                # Explicit subgroup/group headings can refine the scope, but
                # teacher inheritance is permitted only for a strict dated row.
                try:
                    within_scope=all(any(cohort_contains(g, member) for g in prior.groups) for member in groups)
                    op=archive_appointment_row(body,header,post['date'],teacher) if not block.scope_issue and within_scope else None
                except ValueError:
                    op=None
                if op:
                    ev=block.evidence(body);ev['appointment_header']=prior.body
                    operations.append(dict(op,groups=groups,subgroup=sub,text=body,evidence=ev))
                    appointment=(prior,teacher,True)
                    continue
                if not has_rows:
                    unparsed.append(dict(groups=list(prior.groups),text=prior.body,reason='Заголовок компенсаций без строк',evidence=prior.evidence(prior.body)))
                appointment=None
        table_header = re.fullmatch(r'занятия\s+на\s+('+NUMERIC_DATE+r')\s*:', body, re.I)
        if not table_header:
            table_header = re.fullmatch(rf'({NUMERIC_DATE}) \({WEEKDAY_WORD}\):', body, re.I)
        if table_header and not block.scope_issue:
            if table:
                incomplete_table(table)
            table = (block, table_header[1], False, body[0].isdigit())
            continue
        if table:
            pending = table
            prior, when, has_rows, dated = pending
            row = re.fullmatch(r'('+PAIR+r'(?:\s*[-–—]\s*'+PAIR+r')?)\s+пар(?:а|ы)\s*[-–—]\s*('+NAMED_TEACHER+r')[.!]?', body, re.I)
            if dated:
                row = re.fullmatch(
                    rf'({_SLOTS}) пар[аы] [-–—] (?:занятие|лекция|практика) '
                    rf'(?:\((?:лк|пр)\.?\) )?({_RANKED})'
                    r'(?: в рамках курса (?:«[^»]+»|"[^"]+"))?[,]? (?:в )?ауд\.\s*(\d{3,5})\.?', body, re.I)
            table = None
            if (row and not block.scope_issue and block.line == prior.line + 1
                    and block.groups == prior.groups and block.subgroup == prior.subgroup
                    and block.group_text == prior.group_text):
                try:
                    op = parse_statement(f'Занятия {row[2]} пройдут {when} на {row[1]} парах', header, post['date'])
                    if dated:
                        op['rooms'] = [row[3]]
                        op['flags'].append(COMPOUND_REVIEW)
                        op['text_issues'].append(COMPOUND_REVIEW)
                    evidence = block.evidence(body)
                    evidence['table_date'] = when
                    operations.append(dict(op,groups=groups,subgroup=sub,text=body,evidence=evidence))
                    table = (block, when, True, dated)
                    continue
                except ValueError as exc:
                    incomplete_table(pending)
                    unparsed.append(dict(groups=groups,text=body,reason=str(exc),evidence=block.evidence(body)))
                    continue
            incomplete_table(pending)
        if block.scope_issue:
            tagged_transfers = split_tagged_transfer(block, post['date'])
            if tagged_transfers:
                operations.extend(tagged_transfers)
            else:
                unparsed.append({'groups':groups,'text':body,'reason':block.scope_issue,'evidence':block.evidence(body)})
            continue
        try:
            compound = compound_evidence(body, post['date'], sub) if not header else None
        except ValueError:
            compound = None
        if compound:
            operations.extend(dict(op, groups=groups, text=body, evidence=block.evidence(body))
                              for op in compound)
            continue
        try:
            common_practice = common_lecture_and_group_practice(block, post['date'])
        except ValueError:
            common_practice = None
        if common_practice:
            operations.extend(common_practice)
            continue
        try:
            scoped = split_scoped_move(block, post['date'])
        except ValueError:
            scoped = None
        if scoped:
            operations.extend(scoped)
            continue
        if _SHORT_SUB.search(body) and MOVE.search(body) and not re.match(r'экзамены у \d+п/г перенесены:',body,re.I):
            unparsed.append(dict(groups=groups, text=body, evidence=block.evidence(body),
                                 reason='Неясное распределение пар по подгруппам'))
            continue
        matrix = (split_explicit_group_contrast(body, header, groups, post['date'])
                  or split_dated_group_transfers(body, header, groups, post['date'])
                  or split_transfer_matrix(body, header, groups, post['date'])) if not sub else None
        if matrix:
            operations.extend(dict(op,evidence=block.evidence(op['text'])) for op in matrix)
            continue
        subject_transfers=split_subject_transfers(body,header,groups,sub,post['date'])
        if subject_transfers:
            operations.extend(dict(op,evidence=block.evidence(body)) for op in subject_transfers)
            continue
        clauses=(arm for original in split_clauses(body,header) for arm in expand_clause(original,post['date']))
        for clause,scope_issue in clauses:
            clause=clause.strip()
            if not clause:continue
            if (not scope_issue and re.fullmatch(PAIR+r' пара в [а-яё]+ '+NUMERIC_DATE+r' осталась[.]?', clause, re.I)
                    and any(op['type']=='transfer' and op['groups']==groups and op.get('subgroup')==sub
                            and op['source_dates']==date_values(clause,post['date'])
                            and op['source_pairs'] and not set(pair_numbers(clause)) & set(op['source_pairs'])
                            and op.get('evidence', {}).get('line')==block.line for op in operations)):
                # Retain this qualifier for audit and keep publication conservative.
                reason = 'Часть исходных пар остаётся на месте'
                for prior_op in operations:
                    if prior_op.get('evidence', {}).get('line') == block.line:
                        prior_op['flags'].append(reason)
                        prior_op['text_issues'].append(reason)
                        prior_op['evidence']['retained_slot'] = clause
                continue
            statement=clause
            clause_groups=groups
            review_groups=groups
            try:
                syntax=outside_quotes(clause)
                labels=list(INLINE_LESSON_GROUP.finditer(syntax))
                if labels:
                    explicit=list(dict.fromkeys(group_id(m['group']) for m in labels))
                    review_groups=list(dict.fromkeys([*groups,*explicit]))
                    match=labels[0]
                    if (len(labels)!=1 or not slot_prefix(syntax[:match.start()].translate(str.maketrans('()','  ')))
                            or not TEACHER.match(syntax,match.end())
                            or not any(cohort_contains(g,explicit[0]) for g in groups)):
                        raise ValueError('Группа в строке не согласуется с заголовком или областью занятия')
                    clause_groups=explicit
                    # Remove only the resolved label from the language input;
                    # keep the exact printed statement for evidence.
                    clause=clause[:match.start('group')]+clause[match.end('group'):]
                    syntax=outside_quotes(clause)
                inline_ids={next(v for v in m.groups() if v) for m in SUBGROUP_LABEL.finditer(syntax)}
                if len(inline_ids)>1:
                    raise ValueError('Не удалось однозначно распределить пары между подгруппами')
                inline_sub='подгруппа '+next(iter(inline_ids)) if inline_ids else None
                if sub and inline_sub and sub.casefold()!=inline_sub:
                    raise ValueError('Строка и метка указывают разные подгруппы')
                clause_sub=sub or inline_sub
                if not clause_sub and re.search(r'\bподгрупп\w*\b',syntax,re.I):
                    clause_sub='неуточнённая подгруппа'
                mixed = (split_two_date_contrasts(clause, header, post['date'])
                         or repeated_same_day_transfers(clause, header, post['date'])
                         or lecture_transfer_with_practice(clause, header, post['date'])
                         or appointment_with_cancellation(clause, header, post['date'])
                         or recurring_cancellation(clause, header, post['date'])
                         or split_respective_rooms(clause, header, post['date'])
                         or split_parallel_room_appointments(clause, header, post['date'])
                         or split_respective_teacher_slots(clause, header, post['date'])
                         or split_finite_room_dates(clause, header, post['date'])
                         or split_shared_room_list(clause, header, post['date'])
                         or split_exam_moved_list(clause, header, post['date'])) if not scope_issue else None
                if mixed:
                    if any(op.get('subgroup') and clause_sub and op['subgroup'] != clause_sub for op in mixed):
                        raise ValueError('Противоречивые метки подгруппы')
                    operations.extend(dict(op,groups=clause_groups,subgroup=op.get('subgroup') or clause_sub,
                                           text=statement,evidence=block.evidence(statement)) for op in mixed)
                    continue
                try:
                    op=archive_mode(clause,post['date']) if extended and not scope_issue else None
                    if op is None:op=parse_statement(clause,header,post['date'])
                except ValueError:
                    op=archive_addition(clause,header,post['date']) if extended and not scope_issue else None
                    if op is None:raise
                if scope_issue:
                    op['flags'].append(scope_issue)
                    op['text_issues'].append(scope_issue)
                op.update(groups=clause_groups,subgroup=clause_sub,text=statement,evidence=block.evidence(statement))
                if op['type'] == 'scheduled' and (NAMED_GROUP.search(syntax) or WRITTEN_GROUP.search(syntax)):
                    predicate = SCHEDULED.search(syntax)
                    if not predicate or NAMED_GROUP.search(syntax[:predicate.end()]) or WRITTEN_GROUP.search(syntax[:predicate.end()]):
                        raise ValueError('Неоднозначная область действия группы в назначении')
                    operations.extend(assigned_group_slots(op, clause[predicate.end():]))
                    continue
                # Keep the pairing between individual dates and slots rather than
                # collapsing two destinations into a flat date/slot cross product.
                if op['type']=='transfer':
                    move=re.search(r'\bсо?\s+(.+?)\s+на\s+(.+)',clause,re.I)
                    destination_fragment=move[2] if move else None
                    if not move and re.search(r'\bвместо\b',clause,re.I):
                        before,after=re.split(r'\bвместо\b',clause,maxsplit=1,flags=re.I)
                        predicate=SCHEDULED.search(after)
                        if predicate and date_values(after[:predicate.start()],post['date']):
                            destination_fragment=after[predicate.end():]
                        else:
                            destination_fragment=before
                    if NAMED_GROUP.search(clause) or WRITTEN_GROUP.search(clause):
                        source_fragment = clause[:-len(destination_fragment)] if destination_fragment else clause
                        if not destination_fragment or NAMED_GROUP.search(source_fragment) or WRITTEN_GROUP.search(source_fragment):
                            raise ValueError('Неоднозначная область действия группы в переносе')
                        operations.extend(assigned_group_slots(op, destination_fragment))
                        continue
                    if destination_fragment and len(op['destination_dates'])>1:
                        fragments=re.split(
                            r'\s+и\s+(?=(?:(?:на\s+)?'+PAIR+r'\s+пар|'
                            +WEEKDAY_WORD+r'\s+'+NUMERIC_DATE+r'\s+'+PAIR+r'\s+пар))',
                            destination_fragment,flags=re.I)
                        if len(fragments)>1:
                            mapped=[]
                            for fragment in fragments:
                                ds=date_values(fragment,post['date']);ps=pair_numbers(fragment)
                                if len(ds)==1 and ps:mapped.append({'date':ds[0],'pairs':ps})
                            if len(mapped)==len(fragments) and {x['date'] for x in mapped}==set(op['destination_dates']):op['destination_assignments']=mapped
                        elif (len(list(PAIR_RX.finditer(destination_fragment)))==1
                              and not op['destination_times'] and not op['rooms']
                              and slot_prefix(re.sub(r'\b(?:назначен[оыа]|заняти[ея]|практ\.?|лекци[яи])\b',
                                                     '',TEACHER.sub('',destination_fragment),flags=re.I).translate(str.maketrans('()','  ')))
                              and re.search(r'\b(?:на\s+)?'+PAIR+r'\s+пар',destination_fragment,re.I)):
                            # One common pair applies to each listed date. This is
                            # evidence only; it does not prove source cardinality.
                            op['destination_assignments']=[
                                {'date':day,'pairs':op['destination_pairs']} for day in op['destination_dates']]

                if op['type']=='scheduled' and len(op['destination_dates'])>1 and len(list(PAIR_RX.finditer(clause)))==1:
                    # Common pair range explicitly applies to a list of dates.
                    assignments=shared_slot_weekdays(clause,post['date'],op['destination_dates'])
                    for when in op['destination_dates']:
                        item=dict(op,destination_date=when,destination_dates=[when],flags=[f for f in op['flags'] if f not in ('Несколько дат без однозначного назначения','Дата не указана')])
                        item['flags'].extend(weekday_conflicts(when,clause,assignments))
                        item['context_needed']=[f for f in item['flags'] if f in op['context_needed']]
                        item['text_issues']=[f for f in item['flags'] if f not in item['context_needed']]
                        operations.append(item)
                else:operations.append(op)
            except ValueError as exc:
                unparsed.append({'groups':review_groups,'text':statement,'reason':str(exc),'evidence':block.evidence(statement)})
    if table:
        incomplete_table(table)
    if appointment and not appointment[2]:
        prior=appointment[0]
        unparsed.append(dict(groups=list(prior.groups),text=prior.body,reason="Заголовок компенсаций без строк",evidence=prior.evidence(prior.body)))
    # Resolve relative anchors against both possible dates. A post edited
    # after midnight may have retained its original wording or acquired it
    # in the edit. Do not select either meaning without the old revision.
    if relative_edit_ambiguous(post):
        reason = 'Относительная дата в публикации, изменённой в другой день, требует сверки'
        for op in operations:
            if reason not in op['flags']:
                op['flags'].append(reason)
                op['text_issues'].append(reason)
    # Preserve attachments as an explicit unresolved source.
    if post.get('attachments'):unparsed.append({'reason':'Вложение требует отдельного распознавания'})
    return dict(post_id=post.get('id'),operations=operations,unparsed=unparsed,
                status='recognized' if operations and not unparsed else 'review',
                requires_review=bool(unparsed or not operations or any(x['flags'] for x in operations)))


ARCHIVE_BODY_GROUP = re.compile(r'#?([А-ЯЁA-Z]{2,12}[-_]\d{1,3}(?:\.\d+)?(?:кз|мв|[мзяв])?)(?!\w|\.\d)',re.I)


def archive_operation_has_evidence(op):
    # A dated row can explicitly name a different group than the previous
    # section. Reject such a fallback instead of inheriting stale scope.
    mentioned={group_id(m[1]) for m in ARCHIVE_BODY_GROUP.finditer(outside_quotes(op['text']))}
    if mentioned - set(op['groups']):return False
    typ=op['type']
    if typ in ('room','room_from'):
        return bool(op['rooms'])
    if typ=='transfer':
        return bool(op['source_dates'] or op['source_pairs'] or op['source_times'] or
                    op['destination_dates'] or op['destination_pairs'] or op['destination_times'])
    if typ=='scheduled':
        return bool(op['destination_dates'] or op['destination_pairs'] or op['destination_times'] or op.get('recurrence'))
    if typ=='cancel':
        return bool(op['source_dates'] or op['source_pairs'] or op['source_times'] or op['teachers'])
    if typ=='mode_change':
        return bool(op.get('mode') and (op['source_dates'] or op.get('recurrence')))
    # Notices may accompany concrete operations, but cannot establish a change alone.
    return True


# Split a pair of parallel lists only when the whole post matches. Without
# «соответственно» the order is a hypothesis, never authority to move a class.
ORDER_REVIEW = 'Соответствие дат и аудиторий по порядку требует сверки'
HYBRID_REQUIRED = 'Необходима независимая проверка переноса'
PLURAL_FROM = ('понедельников', 'вторников', 'сред', 'четвергов', 'пятниц', 'суббот', 'воскресений')
PLURAL_TO = ('понедельники', 'вторники', 'среды', 'четверги', 'пятницы', 'субботы', 'воскресенья')
PREVIOUS_DAY = ('понедельника', 'вторника', 'среды', 'четверга', 'пятницы', 'субботы', 'воскресенья')
BULLETIN = r'[❗‼!️ ]*#ИОЗ[_-]231\s*[-–—]\s*'
ORDERED = re.compile(
    BULLETIN + r'занятия (?P<teacher>' + RANK + ' ' + NAME + r') перенесены со? '
    r'(?P<before>\w+) (?P<a>\d\d\.\d\d) и (?P<b>\d\d\.\d\d) на '
    r'(?P<after>\w+) (?P<c>\d\d\.\d\d) и (?P<d>\d\d\.\d\d), '
    r'(?P<slots>[IV1-8]+(?:[-–—][IV1-8]+)?) пар(?:а|ы), ауд\. '
    r'(?P<x>\d{3,5}) и (?P<y>\d{3,5})(?P<explicit> соответственно)?\.?', re.I)
LAST_WEEKDAY = re.compile(
    BULLETIN + r'во? (?P<after>\w+) (?P<c>\d\d\.\d\d) пройдут занятия '
    r'(?P<teacher>' + RANK + ' ' + NAME + r') вместо прошедш(?:ей|его) (?P<before>\w+)\. '
    r'На (?P<slots>[IV1-8]+(?:[-–—][IV1-8]+)?) пар(?:е|ах)\. Ауд\. (?P<x>\d{3,5})\.?', re.I)


def supplemental_transfers(post):
    if post.get('attachments') or post.get('copy_history') or not post.get('date'):
        return None
    text = ' '.join(post.get('text', '').split())
    ordered = ORDERED.fullmatch(text)
    m = ordered or LAST_WEEKDAY.fullmatch(text)
    if not m:
        return None
    stamp = post['date']
    def day(key):
        value, = date_values(m[key], stamp)
        return date.fromisoformat(value)
    try:
        gate = HYBRID_REQUIRED
        if ordered:
            src, dst, rooms = [day('a'), day('b')], [day('c'), day('d')], [m['x'], m['y']]
            if len(set(src + dst)) != 4 or len(set(rooms)) != 2:
                return None
            if (any(PLURAL_FROM[d.weekday()] != m['before'].lower() for d in src)
                    or any(PLURAL_TO[d.weekday()] != m['after'].lower() for d in dst)):
                return None
            if not m['explicit']:
                gate = ORDER_REVIEW
        else:
            pub = datetime.fromtimestamp(stamp, old.TZ).date()
            if post.get('edited') and datetime.fromtimestamp(post['edited'], old.TZ).date() != pub:
                return None
            delta = (pub.weekday() - PREVIOUS_DAY.index(m['before'].lower())) % 7
            if not delta or day('c') < pub or old.WEEKDAYS[day('c').weekday()] != m['after'].lower():
                return None
            src, dst, rooms = [pub - timedelta(days=delta)], [day('c')], [m['x']]
        ops = []
        for start, end, room in zip(src, dst, rooms, strict=True):
            literal = (f"#ИОЗ_231 — занятия {m['teacher']} перенесены с {start:%d.%m} "
                       f"на {end:%d.%m}, {m['slots']} пары, ауд. {room}.")
            parsed = _parse_post(dict(post, text=literal))
            op, = parsed['operations']
            if (parsed['unparsed'] or op['text_issues'] or op['type'] != 'transfer'
                    or op['source_dates'] != [start.isoformat()] or op['destination_dates'] != [end.isoformat()]
                    or op['rooms'] != [room] or len(op['teachers']) != 1
                    or not op['destination_pairs'] or op['destination_pairs'] != pair_numbers(m['slots'] + ' пары')):
                return None
            op['text'] = text.split('231', 1)[1].lstrip(' -–—')
            op['evidence'] = dict(op['evidence'], block=op['text'], statement=op['text'])
            op['flags'].append(gate)
            op['text_issues'].append(gate)
            ops.append(op)
        return dict(post_id=post.get('id'), operations=ops, unparsed=[], status='recognized', requires_review=True)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError):
        return None


def parse_post(post) -> ParsedPost:
    supplemental = supplemental_transfers(post)
    if supplemental:
        return supplemental
    primary = _parse_post(post)
    if primary['status'] == 'recognized':
        return primary
    candidate = _parse_post(post, extended=True)
    if (candidate['status'] != 'recognized'
            or not any(op['type'] not in ('notice','reference','pending','withdrawal','denial','comparison_review','limited_negation') for op in candidate['operations'])
            or not all(archive_operation_has_evidence(op) for op in candidate['operations'])):
        return primary
    # Expanded archive grammar is evidence-only until independently corroborated.
    for op in candidate['operations']:
        reason = 'Расширенный архивный формат требует сверки с Excel'
        op['flags'].append(reason)
        op['text_issues'].append(reason)
    candidate['requires_review'] = True
    return candidate
