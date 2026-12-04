"""Shared schedule rules; no I/O or engine dependency."""
from datetime import date
import re
import unicodedata
from zoneinfo import ZoneInfo

GROUP = 'ИОЗ-231'
TZ=ZoneInfo('Europe/Moscow')
MAIL='https://cloud.mail.ru/public/TKBt/bHWaZqMQA'
VK='https://vk.com/dekanat_ign'
# Common spelling used by VK imports, including mixed keyboards and VK dashes.
IOZ_STEM=r'И[^\S\r\n]*[ОO0][^\S\r\n]*[З3]'
GROUP_SEPARATOR=r'(?:(?:[^\S\r\n])|[_‐‑–—−-])*'
IOZ231_TOKEN=rf'(?<![А-ЯЁA-Z0-9]){IOZ_STEM}{GROUP_SEPARATOR}231(?![А-ЯЁA-Z0-9])'
GROUP_RE=re.compile(IOZ231_TOKEN,re.I)
ANY_GROUP_RE=re.compile(rf'(?<![А-ЯЁA-Z0-9]){IOZ_STEM}{GROUP_SEPARATOR}(\d{{3}})(?![А-ЯЁA-Z0-9])',re.I)
DATE_RE=re.compile(r'(?<!\d)(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?!\d)')
TIME_RE=re.compile(r'(?<!\d)([012]?\d)[:.]([0-5]\d)(?!\d)')
MONTHS={'января':1,'февраля':2,'марта':3,'апреля':4,'мая':5,'июня':6,'июля':7,'августа':8,'сентября':9,'октября':10,'ноября':11,'декабря':12}
MONTH_RE=re.compile(r'(?<!\d)(\d{1,2})\s+('+'|'.join(MONTHS)+r')(?:\s+(20\d{2}))?',re.I)
PAIR_TIMES = {
    'V': ('15:40', '17:00'),
    'VI': ('17:10', '18:30'),
    'VII': ('18:40', '20:00'),
    'VIII': ('20:10', '21:30'),
}
WEEKDAYS = ('понедельник', 'вторник', 'среду', 'четверг', 'пятницу', 'субботу', 'воскресенье')
TRANSFER_DATE = rf'(?:{DATE_RE.pattern}|{MONTH_RE.pattern})'
TRANSFER_DAY = '|'.join(WEEKDAYS)
NUMBERED_TRANSFER_RE = re.compile(
    rf'[!❗‼❕\ufe0f]*\s*#?{GROUP_RE.pattern}\s*[-–—:]\s*'
    r'занятие\s+(?:(?:доц\.|проф\.|ст\.\s*пр\.)\s+)?'
    r'(?P<teacher>[А-ЯЁа-яё]+(?:-[А-ЯЁа-яё]+)*)\s+перенесено\s+'
    rf'с\s+(?P<old_pair>V(?:III|II|I)?)\s+пары\s+'
    rf'(?:в\s+(?P<old_day>{TRANSFER_DAY})\s+)?(?P<old_date>{TRANSFER_DATE})\s+'
    rf'на\s+(?P<new_pair>V(?:III|II|I)?)\s+пару\s+'
    rf'(?:в\s+(?P<new_day>{TRANSFER_DAY})\s+)?(?P<new_date>{TRANSFER_DATE})\.?',
    re.I,
)
def _norm(v):return ' '.join(str(v or '').split())
def clean_vk_text(value):
    text=unicodedata.normalize('NFKC',str(value or ''))
    return ''.join(char for char in text if unicodedata.category(char) != 'Cf')

def _target(v):return bool(GROUP_RE.search(clean_vk_text(v)))


def parse_dates(text,ref_year=2026):
    result=set()
    for m in DATE_RE.finditer(text):
        day,month,year=m.groups();yy=int(year) if year else ref_year
        if yy<100:yy+=2000
        try:result.add(date(yy,int(month),int(day)).isoformat())
        except ValueError:pass
    for m in MONTH_RE.finditer(text):
        d,month,y=m.groups()
        try:result.add(date(int(y or ref_year),MONTHS[month.lower()],int(d)).isoformat())
        except ValueError:pass
    return sorted(result)


def parse_time(s):
    m=TIME_RE.search(s)
    if not m:return ''
    h,minute=map(int,m.groups())
    return f'{h:02d}:{minute:02d}' if h<24 else ''


def _set_room(entry, room):
    current = entry.get('room') or ''
    if current != room:
        entry['previous_room'] = current
    else:
        # Reapplying the same bulletin must retain the old room, if known.
        entry.setdefault('previous_room', '')
    entry.update(room=room, changed=True)


