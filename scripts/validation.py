"""Publication invariants independent of network and storage."""
import re
from datetime import date
from scripts.domain import GROUP

def validate_entries(entries, periods, *, group=GROUP):
    """Reject malformed or conflicting rows without losing valid parallel lessons."""
    if not isinstance(entries, list) or not entries:
        raise ValueError('Расписание не содержит занятий')
    result = []
    seen = {}
    def valid_time(value):
        return isinstance(value, str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value)
    for row in entries:
        if not isinstance(row, dict) or row.get('group') != group:
            raise ValueError('Некорректная группа занятия')
        try:
            day = date.fromisoformat(row['date'])
            if day.isoformat() != row['date'] or not any(a <= day <= b for a, b in periods):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise ValueError('Некорректная дата занятия') from None
        start, end = row.get('time'), row.get('end')
        if not valid_time(start) or not (end == '' or valid_time(end) and end > start):
            raise ValueError('Некорректное время занятия')
        subject, ident = row.get('subject'), row.get('id')
        if not isinstance(subject, str) or not subject.strip() or not isinstance(ident, str) or not ident.strip():
            raise ValueError('Нет названия или идентификатора занятия')
        for key in ('kind', 'teacher', 'room', 'parallel_id', 'previous_room', 'previous_teacher', 'previous_time', 'previous_date', 'change_url'):
            if row.get(key) is not None and not isinstance(row[key], str):
                raise ValueError('Некорректное поле занятия: ' + key)
        if 'cancelled' in row and not isinstance(row['cancelled'], bool):
            raise ValueError('Некорректный статус отмены')
        if row.get('previous_time') and not valid_time(row['previous_time']):
            raise ValueError('Некорректное исходное время')
        if row.get('previous_date'):
            try:
                if date.fromisoformat(row['previous_date']).isoformat() != row['previous_date']:
                    raise ValueError()
            except ValueError:
                raise ValueError('Некорректная исходная дата') from None
        if ident in seen:
            if row != seen[ident]:
                raise ValueError('Конфликт идентификаторов занятий')
            continue
        seen[ident] = row
        result.append(row)
    by_day={}
    for row in result:
        if row.get('cancelled') or not row['end']:
            continue
        for other in by_day.setdefault(row['date'],[]):
            overlap=row['time']<other['end'] and other['time']<row['end']
            parallel=row.get('parallel_id') and row.get('parallel_id')==other.get('parallel_id') and row['time']==other['time'] and row['end']==other['end']
            if overlap and not parallel:
                raise ValueError('Пересекающиеся занятия без подтверждённой подгруппы')
        by_day[row['date']].append(row)
    return result


def check_import_size(previous, current):
    # A new semester is checked separately; only a sudden loss within the same semester is suspicious.
    if len(previous) - len(current) >= 10 and len(current) < len(previous) * 0.7:
        raise ValueError('Резкое сокращение расписания: требуется ручная проверка таблицы')


def check_times(old, now, source_live, vk_ok):
    stamp = now.isoformat()
    return {
        'checked_at': stamp,
        'excel_checked_at': stamp if source_live else old.get('excel_checked_at'),
        'vk_checked_at': stamp if vk_ok else old.get('vk_checked_at'),
        'sources_checked_at': stamp if source_live and vk_ok else old.get('sources_checked_at'),
    }


