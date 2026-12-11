"""Explicit configuration for a group; no mutable module-wide target switching."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import re

from scripts import domain

# One authoritative backend registry; pair IV is verified by the teaching sheet.
GROUP_SPECS = {
    'ИОЗ-231': {'slug':'ioz231','sheet':'4иоз','fourth':('14:20','15:30')},
    'ИОЗ-232': {'slug':'ioz232','sheet':'4иоз','fourth':('14:20','15:30')},
    'ИЯЗ-231': {'slug':'iyaz231','sheet':'4ияз','fourth':('14:10','15:30')},
}

def group_pattern(group):
    prefix, number = group.split('-')
    if prefix == 'ИОЗ':
        stem = domain.IOZ_STEM
    elif prefix == 'ИЯЗ':
        stem = r'И[^\S\r\n]*Я[^\S\r\n]*[З3]'
    else:
        stem = r'[^\S\r\n]*'.join(map(re.escape, prefix))
    return re.compile(rf'(?<![А-ЯЁA-Z0-9]){stem}{domain.GROUP_SEPARATOR}{number}(?![А-ЯЁA-Z0-9])', re.I)


@dataclass(frozen=True)
class GroupContext:
    group: str
    pairs: Mapping[int, tuple[str, str]]

    def __post_init__(self):
        if not re.fullmatch(r'[А-ЯЁ]{2,}-[0-9]{3}', self.group):
            raise ValueError('Некорректный идентификатор группы')
        pairs = dict(self.pairs)
        starts = set()
        for n, interval in pairs.items():
            if type(n) is not int or not 1 <= n <= 12 or len(interval) != 2:
                raise ValueError('Некорректная сетка пар')
            start, end = interval
            if not all(isinstance(t, str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', t) for t in (start, end)) or start >= end or start in starts:
                raise ValueError('Некорректное время пары')
            starts.add(start)
            pairs[n] = (start, end)
        if any(a[1] > b[0] for a,b in zip(sorted(pairs.values()),sorted(pairs.values())[1:])):
            raise ValueError('Пересекающиеся пары')
        object.__setattr__(self, 'pairs', MappingProxyType(pairs))

    @property
    def slots(self):
        return {n: interval[0] for n, interval in self.pairs.items()}

    @property
    def ends(self):
        return dict(self.pairs.values())

    def mentions(self, text):
        if self.group == domain.GROUP:
            return domain._target(text)
        return bool(group_pattern(self.group).search(domain.clean_vk_text(text)))

    def includes(self, groups):
        return any(g == self.group or g.startswith(self.group + '.') for g in groups)

DEFAULT_CONTEXT = GroupContext(domain.GROUP, dict(enumerate(domain.PAIR_TIMES.values(),5)))
