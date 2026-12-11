"""Conservative source segmentation for the one-model shadow pipeline.

Only split explicit independent group sections. Preserve exact source chunks,
and include the original heading as context, not as evidence for another group.
Fallback to full-post inference whenever structure is uncertain.
No label access, no application writes.
"""
import json,re
from scripts.qwen_semantic_v3 import infer as infer_full
from scripts.vk_scope import extended_label

GROUP=r'[А-ЯЁA-Z]{2,12}[-_]\d{1,3}(?:\.\d+)?(?:кз|мв|[мзяв])?(?!\w|\.\d)'
# Delimiters require a complete section heading, not arbitrary group mention.
HEADING=re.compile(r'(?im)^[ \t]*(?:группа[ \t]+)?(?P<group>'+GROUP+r'(?:[ \t]*(?:,[ \t]*|и[ \t]+)'+GROUP+r')*)(?P<sub>[ \t]*(?:\d+[ \t]*(?:п[ \t]*/[ \t]*г|подгруппа)|подгруппа[ \t]*\d+))?[ \t]*:?[ \t]*(?=\n|$)')
# Archival fixture transcription may have a dated row on the same line.
INLINE_HEADING=re.compile(r'(?i)(?<!\w)группа[ \t]+(?P<group>'+GROUP+r'(?:[ \t]*,[ \t]*'+GROUP+r')*)(?P<sub>[ \t]*\d+[ \t]*п[ \t]*/[ \t]*г)?[ \t]*(?=\d{1,2}\.\d{1,2}(?!\d)|\b(?:внесены|занятия|уточнены)\b)')
TAG=re.compile(r'#'+GROUP,re.I)
PREAMBLE=re.compile(r'^[\s!‼❗✅📌⚠️.,:;—–\-]*(?:(?:внимание|напоминаем)[\s!‼❗✅📌⚠️.,:;—–\-]*)?$',re.I)
DATE=re.compile(r'\b\d{1,2}\.\d{1,2}(?:\.\d{2,4})?\b')
ACTION=re.compile(r'\b(?:заняти[еяй]|лекци[яий]|практ\w*|пар[аы]|назначен\w*|уточнен\w*|внесены|перенес\w*)\b',re.I)
CROSS=re.compile(r'\b(?:соответственно|аналогично|как\s+у|обеих\s+групп|всех\s+групп|для\s+обеих|см\.\s+выше|то\s+же|одновременно\s+с|вместе\s+с)\b',re.I)

def partition(text):
    """Return exact non-overlapping source sections or None. Never drop text."""
    if not isinstance(text,str) or len(text)>12000:return None
    if CROSS.search(text):return None
    # Literal escaped newlines and shared-scope tails are unsafe boundaries.
    if '\\n' in text or re.search(r'\bдля\s+всех\b',text,re.I):return None
    if re.search(r'[«“"][^»”"\n]*(?:\n|$)',text):
        # Fail closed for quoted spans with ambiguous boundaries.
        # Complete single-line quoted text is allowed by the check below.
        for line in text.splitlines():
            if line.count('"')%2 or line.count('«')!=line.count('»') or line.count('“')!=line.count('”'):return None
    matches=list(HEADING.finditer(text))
    # Prefer structurally complete line headings. Inline headings only when
    # every section explicitly starts with "Группа", with dated/action body.
    if len(matches)<2:matches=list(INLINE_HEADING.finditer(text))
    if not 2<=len(matches)<=8:return None
    # Do not split if some "Группа ..." labels were not accounted for.
    explicit=list(re.finditer(r'(?i)(?<!\w)группа[ \t]+'+GROUP,text))
    if any(not any(m.start()<=x.start()<m.end() for m in matches) for x in explicit):return None
    preamble=text[:matches[0].start()]
    header=TAG.sub('',preamble)
    # Workbook-tab pointers are metadata, not scope or lesson facts.
    header=re.sub(r'\(\s*вкладка\s+[\w .-]{1,24}\s*\)', '', header, flags=re.I)
    if not PREAMBLE.fullmatch(header):return None
    sections=[]
    for i,m in enumerate(matches):
        end=matches[i+1].start() if i+1<len(matches) else len(text)
        body=text[m.end():end]
        if not body.strip() or not ACTION.search(body):return None
        # A later hashtag may change or qualify scope: retain whole post.
        if TAG.search(body):return None
        # No splitting if an independent shared tail/intro is plausible.
        if re.search(r'(?im)^\s*(?:для\s+всех|общая\s+аудитория|все\s+занятия|ауд\.\s*\d+)\b',body):return None
        sections.append({'start':m.start(),'end':end,'heading':m.group(0),'text':text[m.start():end]})
    if preamble+''.join(x['text'] for x in sections)!=text:return None
    return {'preamble':preamble,'sections':sections}

def infer(post,library,*,generate=infer_full):
    plan=partition(post['text'])
    if not plan:
        out=generate(post,library)
        out.update(segmented=False,segment_count=1,segmentation_reason='no safe independent group boundaries')
        return out
    parts=[]
    statuses=[]
    ops=[]
    repaired_ops=[]
    examples=[]
    for section in plan['sections']:
        # No inherited group hashtags: preamble must be pure attention and
        # scope tags; this fragment explicitly declares its own group(s).
        fragment=dict(post,text=section['text'])
        raw=generate(fragment,library)
        parts.append({'start':section['start'],'end':section['end'],'heading':section['heading'],'result':raw})
        if raw.get('finish_reason')!='stop':
            return {'reply':'','finish_reason':'segment_failure','segments':parts,'segmented':True,'segment_count':len(plan['sections'])}
        try:
            ans=json.loads(raw['reply'])
            fixed=json.loads(raw.get('repaired_reply',raw['reply']))
            if ans['статус'] not in ('изменение','нет замены','неуточненное изменение') or type(ans['операции']) is not list:
                raise ValueError('bad fragment envelope')
            if (ans['статус']=='изменение')!=bool(ans['операции']):raise ValueError('inconsistent fragment')
            statuses.append(ans['статус'])
            ops.extend(ans['операции'])
            repaired_ops.extend(fixed['операции'])
            examples.extend(raw.get('examples',[]))
        except (ValueError,TypeError,KeyError):
            return {'reply':'','finish_reason':'segment_failure','segments':parts,'segmented':True,'segment_count':len(plan['sections'])}
    # Mixed concrete and unresolved parts cannot be faithfully represented by
    # the current envelope. Fail closed, never pretend complete extraction.
    if 'изменение' in statuses and 'неуточненное изменение' in statuses:
        return {'reply':'','finish_reason':'mixed_unresolved','segments':parts,'segmented':True,'segment_count':len(plan['sections'])}
    status='изменение' if ops else 'неуточненное изменение' if 'неуточненное изменение' in statuses else 'нет замены'
    return {'reply':json.dumps({'статус':status,'операции':ops},ensure_ascii=False),
            'repaired_reply':json.dumps({'статус':status,'операции':repaired_ops},ensure_ascii=False),
            'finish_reason':'stop','segmented':True,'segment_count':len(parts),
            'segments':parts,'examples':sorted(set(examples)),
            'corrections':[c for p in parts for c in p['result'].get('corrections',[])]}
