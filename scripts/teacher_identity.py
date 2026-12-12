"""Shared teacher surname matching."""

from functools import lru_cache


def surname(value):
    return value.casefold().split()[-1].rsplit('.',1)[-1].replace('ё','е') if value else ''

@lru_cache(maxsize=512)
def forms(value):
    s=surname(value);out={s}
    if s.endswith(('ов','ев','ин','ын','ий','ский','цкий')):
        if s.endswith('ий'):out.add(s[:-2]+'ого')
        else:out.add(s+'а')
    if s.endswith(('ова','ева','ина','ына')):out.add(s[:-1]+'ой')
    if s.endswith('ая'):out.add(s[:-2]+'ой')
    if s.endswith(('ко','ман','ер','ель')):out.add(s+'а')
    # Confirmed spelling in the 4ияз workbook and VK announcement 20382.
    if s == 'шаповал':out.add('шаповала')
    return frozenset(out)

