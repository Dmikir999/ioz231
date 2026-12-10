"""Structural boundaries and scope evidence for VK timetable bulletins."""
from dataclasses import dataclass
import re

GROUP_ID = r'[А-ЯЁA-Z]{2,}[ _‐‑–—−-]?\d{1,3}(?:\.\d+)?[мМзЗ]?(?!\w|\.\d)'
TAG = re.compile(r'#(?P<id>'+GROUP_ID+r')', re.I)
SUBGROUP_LIST = r'подгрупп[ауые]\s+(?:(?:№|No)\s*)?\d+(?:\s*(?:,|\bи\b)\s*\d+)*'
QUALIFIER = SUBGROUP_LIST+r'|КВ'
GROUP_ITEM = r'#?'+GROUP_ID+r'(?:\s*,?\s*(?:'+QUALIFIER+r'))?'
# The dean's office sometimes omits commas between explicit hashtags.
# A missing comma is safe only when the next item begins with a hashtag.
# Do not interpret an arbitrary sequence of bare identifiers as a list.
GROUP_LIST = GROUP_ITEM+r'(?:(?:[ \t]*,[ \t]*|[ \t]+(?=#))'+GROUP_ITEM+r')*'
QUALIFIED_TAG = re.compile(r'#?(?P<id>'+GROUP_ID+r')(?:\s*,?\s*(?P<sub>'+QUALIFIER+r'))?', re.I)
INTRO = r'[^\w#«»“”"()]*(?:групп[ауые]\s+)?'
LEADING = re.compile(r'^'+INTRO+r'(?P<tags>'+GROUP_LIST+r')\s*[—–:-]\s*(?P<body>\S.*)$', re.I)
GROUP_LINE = re.compile(r'^'+INTRO+r'(?P<tags>'+GROUP_LIST+r')\s*:?\s*$', re.I)
ATTENTION = re.compile(r'^\W*внимание\W*?(?P<tags>(?=#)'+GROUP_LIST+r')\s*[!:]?\s*$', re.I)
SUBGROUP = re.compile(r'^\W*(?P<sub>подгруппа\s+(?:(?:№|No)\s*)?\d+)(?:\s*[—–:]\s*(?P<body>.*))?$', re.I)
HEADER = re.compile(r'^\W*(?:изменени[ея]\s+аудиторий|изменения\s+в\s+расписании)(?:\s+(?:на|в|во)\b[^:]*\d[^:]*)?\s*:?$', re.I)
HEADER_QUALIFIERS = (
    re.compile(r'\b(?:предварительно|ориентировочно|возможно|под\s+вопросом|при\s+условии|в\s+случае|планируется|если)\b',re.I),
    re.compile(r'\bподгрупп\w*\b',re.I),
)
CUT = re.compile(r'[;.!?]\s*(?='+INTRO+GROUP_LIST+r'\s*[—–:-]\s*\S)', re.I)
QUOTED = re.compile(r'«[^»]*»|“[^”]*”|"[^"]*"')
SCOPE_UNCLEAR = 'Упоминание группы внутри текста не определяет, к какой группе относится изменение'


# Archive-era section headings. Only accept complete labels, never guess from prose.
EXT_ID = r'[А-ЯЁA-Z]{2,12}[ _‐‑–—−-]+\d{1,3}(?:\.\d+)?(?:кз|мв|[мзяв])?(?!\w|\.\d)'
EXT_SUB = (r'(?:подгрупп[ауые]\s+(?:(?:№|No)\s*)?\d+(?:\s*(?:,|\bи\b)\s*\d+)*'
           r'|\d+\s*(?:-я|-й|-ая)?\s*(?:п\s*[/\\]\s*г|подгруппа)'
           r'|(?:КВ\s*\d+\s*(?:группа|гр\.?|гр)|\d+\s*(?:группа|гр\.?)\s*КВ)|КВ)')
EXT_ITEM = r'#?'+EXT_ID+r'(?:\s*,?\s*(?:\(\s*'+EXT_SUB+r'\s*\)|'+EXT_SUB+r'))?'
EXT_LIST = EXT_ITEM+r'(?:(?:\s*[,./]\s*|\s+и\s+|\s+(?=#))'+EXT_ITEM+r')*'
EXT_TAB = r'(?:\s*\(\s*вкладк[аи]\s+[\w\s.-]+\))?'
EXT_WHOLE = re.compile(r'^\W*(?:(?:внимание|напоминаем)\W+)?(?:групп[ауые]\s+)?(?P<tags>'+EXT_LIST+r')'+EXT_TAB+r'\s*[,!:]*\s*$',re.I)
EXT_LEAD = re.compile(r'^\W*(?:групп[ауые]\s+)?(?P<tags>'+EXT_LIST+r')'+EXT_TAB+r'\s*,?\s*[—–:-]\s*(?P<body>\S.*)$',re.I)
EXT_QUAL = re.compile(r'#?(?P<id>'+EXT_ID+r')(?:\s*,?\s*(?:\(\s*(?P<sub1>'+EXT_SUB+r')\s*\)|(?P<sub2>'+EXT_SUB+r')))?',re.I)


def extended_label(line):
    # Numbered section headings (not arbitrary numbered prose).
    candidate=re.sub(r'^\s*\d{1,2}\.\s*(?=группа\s+)', '', line, flags=re.I)
    m=EXT_LEAD.fullmatch(candidate) or EXT_WHOLE.fullmatch(candidate.rstrip('.'))
    if not m:return None
    tags=m['tags']; labels=[]
    for t in EXT_QUAL.finditer(tags):
        raw=t['sub1'] or t['sub2']
        qualifier=None
        if raw:
            if re.search(r'\bКВ\b',raw,re.I):
                qualifier='КВ'+(' '+re.search(r'\d+',raw)[0] if re.search(r'\d+',raw) else '')
            else:qualifier=normalize_subgroup(raw)
        labels.append((group_id(t['id']),qualifier))
    if len(labels)>1 and labels[-1][1] and all(not q for _,q in labels[:-1]):
        # The written trailing qualifier may cover the whole list or only
        # its last member. Do not select either meaning in the new grammar.
        return None
    return tags,tuple(labels),m.groupdict().get('body')


def group_id(value):
    return re.sub(r'[ _‐‑–—−-]+','-',value.upper())


def normalize_subgroup(value):
    if not value:
        return None
    if value.upper()=='КВ':
        return 'КВ'
    numbers = re.findall(r'\d+', value)
    return ('подгруппа ' if len(numbers) == 1 else 'подгруппы ') + ', '.join(numbers)


def outside_quotes(text):
    """Mask quoted names/titles without moving evidence offsets."""
    return QUOTED.sub(lambda match:' '*len(match[0]),text)


def split_outside(pattern, text):
    """Split at recognized delimiters, not punctuation inside a quoted subject."""
    protected = tuple(m.span() for m in QUOTED.finditer(text))
    start = 0
    for m in pattern.finditer(text):
        if any(a <= m.start() < b for a,b in protected):
            continue
        yield text[start:m.start()]
        start = m.end()
    yield text[start:]


@dataclass(frozen=True)
class ScopeBlock:
    groups: tuple[str, ...]
    subgroup: str | None
    header: str
    body: str
    group_text: str
    line: int
    scope_issue: str | None = None

    def evidence(self, statement):
        return {'line':self.line,'group_text':self.group_text,'shared_header':self.header,
                'block':self.body,'statement':statement}


def blocks(normalized, *, extended=False):
    """Yield scoped blocks. Only structural labels can assign or change scope."""
    headings=[]
    qualifiers=()
    group_text=''
    subheading=None
    uncertain=()
    for number,physical_line in enumerate(normalized.splitlines(),1):
        for chunk in split_outside(CUT,physical_line):
            line=chunk.strip()
            if not line:
                continue
            if HEADER.fullmatch(line):
                # Replace a previous date, not safety qualifiers in the
                # shared preamble. Never copy a date from such qualifiers.
                context=' '.join(headings)
                headings=[match[0] for pattern in HEADER_QUALIFIERS if (match:=pattern.search(context))]
                headings.append(line)
                qualifiers=()
                group_text=''
                subheading=None
                uncertain=()
                continue
            subgroup=SUBGROUP.fullmatch(line)
            if subgroup:
                if qualifiers:
                    subheading=normalize_subgroup(subgroup['sub'])
                    if not subgroup['body']:
                        continue
                    line=subgroup['body']
                    lead=None
                else:
                    # An isolated subgroup label cannot identify an entire group.
                    headings.append(line)
                    continue
            else:
                lead=LEADING.fullmatch(line)
            if not subgroup:
                extra = extended_label(line) if extended else None
                if extra:
                    group_text,qualifiers,extra_body=extra
                    subheading=None
                    uncertain=()
                    if not extra_body:
                        continue
                    line=extra_body
                    lead=None
                    # Explicit group label is already consumed.
                label=None if extra else lead or GROUP_LINE.fullmatch(line) or ATTENTION.fullmatch(line)
                if not extra and not label and re.match(r'^\W*групп[ауые]\s+#?'+GROUP_ID, line, re.I):
                    # A malformed or unsupported section label must terminate
                    # the preceding group scope, even without a hashtag.
                    mentioned = tuple(group_id(m['id']) for m in QUALIFIED_TAG.finditer(line))
                    uncertain = tuple(dict.fromkeys((*uncertain, *(g for g,_ in qualifiers), *mentioned)))
                if label:
                    group_text=label['tags']
                    labels = list(QUALIFIED_TAG.finditer(group_text))
                    qualifiers = tuple((group_id(t['id']), normalize_subgroup(t['sub'])) for t in labels)
                    # A comma-separated subgroup after several group codes may
                    # qualify the whole list. Keep every listed group restricted.
                    if len(labels) > 1 and all(not t['sub'] for t in labels[:-1]):
                        last = labels[-1]
                        if last['sub'] and last['sub'].lower().startswith('подгрупп'):
                            boundary = group_text[last.end('id'):last.start('sub')]
                            if ',' in boundary:
                                qualifiers = tuple((group, qualifiers[-1][1]) for group, _ in qualifiers)
                    subheading=None
                    uncertain=()
                    if not lead:
                        continue
                    line=lead['body']

            header=' '.join(headings)
            groups=tuple(dict.fromkeys(g for g,_ in qualifiers))
            quoted=tuple(m.span() for m in QUOTED.finditer(line))
            inline_groups=tuple(group_id(t['id']) for t in TAG.finditer(line)
                                if not any(a<=t.start()<b for a,b in quoted))
            if inline_groups:
                # A hashtag in prose can be a comparison, exception, or aside.
                # Explicit assignments inside a transfer matrix are handled by
                # the grammar; hashtags here are not new section labels.
                uncertain=tuple(dict.fromkeys((*uncertain,*groups,*inline_groups)))
            if uncertain:
                yield ScopeBlock(uncertain,None,header,line,group_text,number,SCOPE_UNCLEAR)
                continue
            if not groups:
                headings.append(line)
                continue
            if any(q for _,q in qualifiers):
                for group, qualifier in qualifiers:
                    issue=None
                    if qualifier and subheading and qualifier.casefold()!=subheading:
                        issue='Строка и заголовок указывают разные подгруппы'
                    yield ScopeBlock((group,),qualifier or subheading,header,line,group_text,number,issue)
            else:
                yield ScopeBlock(groups,subheading,header,line,group_text,number)
