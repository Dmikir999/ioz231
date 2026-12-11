"""V4 shadow extraction: deterministic evidence, narrow repairs, one model.
No timetable writes, no labels in inference, no silent guessing.
"""
import copy,json,re
from datetime import datetime
from scripts import vk_language as lang
from scripts.qwen_semantic_v2 import MODEL,TZ,call,retrieve,dates,group,norm
from scripts.qwen_semantic_v3 import PROMPT,schema,full_example
from scripts.qwen_evidence_repair import repair as v3_repair
from scripts.qwen_segmented import partition,GROUP

GROUP_RX=re.compile(r'(?<!\w)#?'+GROUP,re.I)
SUB=re.compile(r'(?<!\w)(?:(\d+)\s*(?:п\s*/\s*г|подгруппа)|подгруппа\s*(\d+))\b',re.I)
INSTEAD_DATE=re.compile(r'\bвместо\s+(?:(?:в|во)\s+)?(?:понедельника|вторника|среды|четверга|пятницы|субботы|воскресенья)?\s*(\d{1,2}\.\d{1,2}(?:\.\d{2,4})?)(?!\d|\.\d)',re.I)
RECURRENCE=re.compile(r'\bпо\s+(?:понедельникам|вторникам|средам|четвергам|пятницам|субботам|воскресеньям)\s+(?:под|над)\s+чертой\b',re.I)
SUBJECT=re.compile(r'\b(?:заняти[еяй]|пары?)\s+по\s+[«"]([^»"\n]+)[»"]',re.I)
PENDING=re.compile(r'\b(?:о\s+дате\s+переноса\s+сообщим\s+позже|дата\s+переноса\s+будет\s+сообщена\s+позже)\b',re.I)
UNSPEC=re.compile(r'\b(?:внесены\s+корректировки\s+в\s+расписание|изменения\s+в\s+расписании|уточнено\s+расписание)\b',re.I)
CUE=re.compile(r'\b(?:перен[её]с\w*|отмен\w*|назначен\w*|пройд[её]т|пройдут|не\s+будет|ауд\.|дистанционно|сферум)\b',re.I)

def uniq(values):return list(dict.fromkeys(values))

def facts(text,stamp):
    """Literal inventory; the model assigns relations, not new values."""
    clean=lang.normalize(text)
    result={'группы':uniq(group(m.group()) for m in GROUP_RX.finditer(text)),
            'подгруппы':uniq(m[1] or m[2] for m in SUB.finditer(text)),
            'преподаватели':uniq(m[1] for m in lang.TEACHER.finditer(clean)),
            'аудитории':uniq(x for m in lang.ROOMS.finditer(clean) for x in re.findall(r'\d{3,5}[А-Яа-я]?',m[1])),
            'предметы':uniq(m[1] for m in SUBJECT.finditer(text)),
            'периодичность':uniq(m.group() for m in RECURRENCE.finditer(text))}
    for key,fn in [('даты',lambda:lang.date_values(clean,stamp)),('пары',lambda:lang.pair_numbers(clean))]:
        try:result[key]=fn()
        except (ValueError,TypeError):result[key]=None
    return result

def sections(post):
    """Maintain source offsets; only partition independent explicit sections."""
    plan=partition(post['text'])
    if not plan:return [(0,len(post['text']),post['text'])]
    return [(s['start'],s['end'],s['text']) for s in plan['sections']]

def operation_groups(op):return {group(x) for x in op.get('группы',[])}

def normalized_dates(vals,stamp):return {dates(v,stamp) for v in vals}

def instead_evidence(text,stamp):
    """A single explicit instead-date transfer; reject ambiguous mappings."""
    matches=list(INSTEAD_DATE.finditer(text))
    if len(matches)!=1:return None
    m=matches[0]
    # Restrict to a single appointment. A following action/date is not inherited.
    before,after=text[:m.start()],text[m.end():]
    if not re.fullmatch(r'[\s).!,]*',after):return None
    if not lang.SCHEDULED.search(before) or lang.CANCEL.search(before):return None
    if re.search(r'\b(?:соответственно|аналогично|вместо)\b',before,re.I):return None
    try:
        src=lang.date_values(m.group(),stamp)
        dst=lang.date_values(before,stamp)
        new_pairs=lang.pair_numbers(lang.normalize(before))
        if len(src)!=1 or len(dst)!=1 or src==dst:return None
        if set(lang.date_values(text,stamp))!=set(src+dst):return None
    except (ValueError,TypeError):return None
    return {'src':src[0],'dst':dst[0],'pairs':new_pairs}

def repair(post,answer):
    """Conservative repair of only independently supported relations.
    Keep unresolved/unsupported operations for review, never authorize writes.
    """
    result,changes=v3_repair(post,answer)
    if not isinstance(result,dict) or not isinstance(result.get('операции'),list):return result,changes
    ops=result['операции']; stamp=post['date']; text=post['text']
    blocks=[(t,facts(t,stamp),instead_evidence(t,stamp)) for _,_,t in sections(post)]
    for op in ops:
        if not isinstance(op,dict):continue
        # Find a unique explicit group/date relation; no fuzzy matching or gold.
        try:
            candidates=[]
            for t,f,e in blocks:
                if not e or op.get('тип') not in ('назначение','перенос'):continue
                if operation_groups(op)!=set(f['группы']):continue
                if normalized_dates(op.get('старые даты',[]),stamp)!={e['src']}:continue
                if normalized_dates(op.get('новые даты',[]),stamp)!={e['dst']}:continue
                if set(op.get('новые пары',[]))!=set(e['pairs']):continue
                if op.get('старые пары',[]) and set(op['старые пары'])!=set(e['pairs']):continue
                candidates.append(e)
            if len(candidates)==1:
                if op['тип']!='перенос' or op.get('старые пары'):
                    op['тип']='перенос';op['старые пары']=[]
                    changes.append('explicit instead-date transfer; source pairs absent')
        except (ValueError,TypeError,KeyError):pass
    if len(ops)==1 and isinstance(ops[0],dict):
        op=ops[0]; f=facts(text,stamp)
        # Fill explicit quoted subject only in a single unambiguous operation.
        if (len(f['предметы'])==1 and not op.get('предмет') and
            operation_groups(op)==set(f['группы']) and len(f['даты'] or [])==1 and
            op.get('тип')=='назначение' and not re.search(r'\bвместо\b',text,re.I)):
            op['предмет']=f['предметы'][0];changes.append('explicit quoted subject')
        if op.get('тип')=='периодическая аудитория' and len(f['периодичность'])==1 and op.get('повтор') in ('','впредь',None):
            op['повтор']=f['периодичность'][0];changes.append('explicit recurring weekday/week parity')
        # Repair contradictory envelope only when the text itself proves intent.
        if op.get('тип')=='отмена' and lang.CANCEL.search(text) and op.get('старые даты') and not op.get('новые даты'):
            if result.get('статус')!='изменение':
                result['статус']='изменение';changes.append('explicit cancellation status')
        if op.get('тип')=='перенос' and PENDING.search(text) and op.get('старые даты') and not op.get('новые даты'):
            op['тип']='ожидание переноса';result['статус']='изменение';changes.append('explicit pending transfer')
    if not ops and result.get('статус')=='изменение' and UNSPEC.search(text) and not CUE.search(text):
        result['статус']='неуточненное изменение';changes.append('unspecified schedule notice')
    return result,changes

def infer_fragment(post,library,*,thinking=False,mode='rag'):
    chosen=retrieve(post,library,k=3) if mode=='rag' else [e for e in library if e.get('fixed') and max(e['date'],e.get('edited',0))<post['date']][:3]
    prompt=PROMPT+"""
Вход содержит независимо найденные факты. Они не определяют связи: проверяй исходный текст.
Даты, номера пар, аудитории, подгруппы не угадывай. Если «вместо ДАТЫ», это перенос, а не назначение. Номер новой пары не становится старым. Для «по средам под чертой» сохраняй всю периодичность. Отмена занятия является изменением. «О дате переноса сообщим позже» — ожидание переноса. СФЕРУМ — формат, не аудитория. Не переносить фамилию между группами.
"""
    for e in chosen:
        prompt+='\nПример:\n'+e['text']+'\n'+json.dumps(full_example(e['expected']),ensure_ascii=False,separators=(',',':'))
    payload={'model':MODEL,'temperature':0,'seed':42,'max_tokens':3000 if thinking else 1500,
      'chat_template_kwargs':{'enable_thinking':thinking},
      'response_format':{'type':'json_object','schema':schema()},
      'messages':[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'published':datetime.fromtimestamp(post['date'],TZ).date().isoformat(),'text':post['text'],'факты':facts(post['text'],post['date'])},ensure_ascii=False)}]}
    c=call('/v1/chat/completions',payload)['choices'][0]
    return {'reply':c['message']['content'],'finish_reason':c['finish_reason'],'examples':[e['id'] for e in chosen]}

def infer(post,library,*,generate=infer_fragment,thinking=False,mode='rag',split=True):
    parts=sections(post) if split else [(0,len(post['text']),post['text'])]
    records=[]; ops=[]; raw_ops=[]; statuses=[]; raw_statuses=[]; corrections=[]
    for start,end,t in parts:
        fragment=dict(post,text=t)
        raw=generate(fragment,library,thinking=thinking,mode=mode)
        records.append({'start':start,'end':end,'result':raw})
        if raw.get('finish_reason')!='stop':
            return {'reply':'','finish_reason':'segment_failure','segments':records}
        try:
            a=json.loads(raw['reply']); fixed,changes=repair(fragment,a)
            for x in (a,fixed):
                if x['статус'] not in ('изменение','нет замены','неуточненное изменение') or type(x['операции']) is not list:raise ValueError('bad envelope')
            statuses.append(fixed['статус']);raw_statuses.append(a['статус'])
            raw_ops.extend(a['операции']);ops.extend(fixed['операции']);corrections.extend(changes)
        except (ValueError,TypeError,KeyError,AttributeError):
            return {'reply':'','finish_reason':'segment_failure','segments':records}
    def envelope(st,op):
        if 'изменение' in st and 'неуточненное изменение' in st:return None
        if any(s=='изменение' for s in st)!=bool(op):return None
        return {'статус':'изменение' if op else 'неуточненное изменение' if 'неуточненное изменение' in st else 'нет замены','операции':op}
    a=envelope(statuses,ops); b=envelope(raw_statuses,raw_ops)
    if a is None:
        return {'reply':'','finish_reason':'mixed_or_invalid','segments':records,'partial_operations':ops,'statuses':statuses}
    return {'reply':json.dumps(a,ensure_ascii=False),'raw_reply':json.dumps(b,ensure_ascii=False) if b else '',
            'finish_reason':'stop','segments':records,'corrections':corrections,'segment_count':len(parts)}
