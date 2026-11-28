"""Shared teacher surname matching."""
import re

def surname(value):
    return re.sub(r'ё','е',value.casefold().split()[-1].rsplit('.',1)[-1]) if value else ''

def forms(value):
    s=surname(value);out={s}
    if s.endswith(('ов','ев','ин','ын','ий','ский','цкий')):
        if s.endswith('ий'):out.add(s[:-2]+'ого')
        else:out.add(s+'а')
    if s.endswith(('ова','ева','ина','ына')):out.add(s[:-1]+'ой')
    if s.endswith('ая'):out.add(s[:-2]+'ой')
    if s.endswith(('ко','ман','ер','ель')):out.add(s+'а')
    return out

