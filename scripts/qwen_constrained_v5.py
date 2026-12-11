"""V5 bounded hybrid. Strict structural routes first, Qwen for remaining relations.
Candidates are shadow-only, even for deterministic routes.
"""
import json,re
from datetime import datetime
from scripts import vk_language as lang
from scripts.qwen_evidence_v4 import facts,sections,instead_evidence,repair,uniq,GROUP_RX,UNSPEC,CUE
from scripts.qwen_semantic_v2 import MODEL,TZ,call,retrieve,group
from scripts.qwen_semantic_v3 import PROMPT,schema,full_example

def envelope(status,ops=()):
    return {'статус':status,'операции':list(ops)}

def direct(post):
    """Only recognize narrow source grammars; return None if ambiguous."""
    text=post['text']; stamp=post['date']
    # Group tags in file-link paragraphs are not the scope of an institute-wide directive.
    lines=text.splitlines()
    head=lines[0] if lines else text
    if re.search(r'\bвсе\s+занятия\s+института\s+гуманитарных\s+наук\s+пройдут\s+в\s+сферум\b',head,re.I):
        f=facts(head,stamp)
        if len(f['даты'] or [])==1 and not f['группы'] and not f['пары'] and not f['преподаватели'] and all(re.match(r'^\s*(?:ниже\s+прикрепляем\s+файлы\s+со\s+ссылками|у\s+групп[ыа]?\s+.*ссылки\s+были\s+опубликованы)',l,re.I) for l in lines[1:] if l.strip()):
            return envelope('изменение',[{'тип':'дистанционно','старые даты':f['даты'],'охват':'весь институт'}])
    f=facts(text,stamp)
    # Corrections without any concrete changed field are not executable room changes.
    if UNSPEC.search(text) and not re.search(r'\b(?:перен[её]с\w*|отмен\w*|назначен\w*|пройд[её]т|пройдут|не\s+будет|дистанционно|сферум|аудитор\w*)\b',text,re.I) and not f['даты'] and not f['пары'] and not f['аудитории']:
        # Require correction wording in every explicit group section.
        chunks=sections(post)
        if all(UNSPEC.search(t) for _,_,t in chunks):
            return envelope('неуточненное изменение')
    # Link routing for already joint remote lessons, not a change of format.
    if re.search(r'\bсовместные\s+дистанционные\s+занятия\s+с\s+группой\b',text,re.I) and re.search(r'\bбудут\s+проходить\s+по\s+ссылкам\s+группы\b',text,re.I) and not re.search(r'\b(?:перен[её]с\w*|отмен\w*|вместо|теперь|впредь|измен[её]н\w*|не\s+будет)\b',text,re.I) and not f['даты'] and not f['пары'] and not f['аудитории']:
        return envelope('нет замены')
    return None

def signature(text):
    patterns=(r'\bвместо\b',r'\bперен[её]с\w*',r'\bназначен\w*',r'\bотмен\w*|не\s+будет',
              r'\bауд\.|аудитор\w*',r'\bдистанционно|сферум',r'\bподгрупп\w*|\bп/г',
              r'\bпод\s+чертой|над\s+чертой',r'\bссылк\w*',r'\bуточнен\w*|корректиров\w*',
              r'\bгруппа\s+[А-ЯЁA-Z]+[-_]\d')
    return {i for i,p in enumerate(patterns) if re.search(p,text,re.I)}

def examples_for(post,library,k=3):
    # Re-rank chronological candidates by structure, not merely identical names.
    pool=retrieve(post,library,k=len(library))
    sig=signature(post['text'])
    def key(e):
        es=signature(e['text'])
        return len(sig&es)/max(1,len(sig|es))
    return sorted(pool,key=key,reverse=True)[:k]

def bounded_schema(f):
    """Dynamic literal domains only for explicitly detected facts.
    Empty or uncertain domains remain open; validation is independent.
    """
    s=schema()
    props=s['properties']['операции']['items']['properties']
    fields={'группы':'группы','старые даты':'даты','новые даты':'даты',
            'старые пары':'пары','новые пары':'пары','аудитории':'аудитории','подгруппы':'подгруппы'}
    for field,key in fields.items():
        vals=f.get(key)
        if vals:
            props[field]['items']['enum']=vals
    return s

def infer_fragment(post,library,*,thinking=False,mode='rag'):
    f=facts(post['text'],post['date'])
    chosen=examples_for(post,library) if mode=='rag' else retrieve(post,library,k=3)
    prompt=PROMPT+"""
Реши только связи между явно указанными фактами. Даты в ответе — ISO YYYY-MM-DD, из списка фактов, если он непуст. Пустой список означает не указано. Не придумывай исходные пары при переносе. «Вместо даты» означает перенос. Заголовок с датой наследуется только относящимися к нему строками. Не переносить фамилию между независимыми строками. СФЕРУМ — формат, не аудитория. Ссылки на уже дистанционные занятия сами по себе не изменение. Ожидание переноса и отмена — конкретные изменения, если известны затронутые занятия.
"""
    # Examples must obey the same date encoding as the current request.
    for e in chosen:
        a=full_example(e['expected'])
        for op in a['операции']:
            for key in ('старые даты','новые даты'):
                try:
                    from scripts.qwen_semantic_v2 import dates
                    op[key]=[dates(v,e['date']) for v in op[key]]
                except (ValueError,TypeError):pass
        prompt+='\nПример:\n'+e['text']+'\n'+json.dumps(a,ensure_ascii=False,separators=(',',':'))
    payload={'model':MODEL,'temperature':0,'seed':42,'max_tokens':3000 if thinking else 1500,
        'chat_template_kwargs':{'enable_thinking':thinking},
        'response_format':{'type':'json_object','schema':bounded_schema(f)},
        'messages':[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'published':datetime.fromtimestamp(post['date'],TZ).date().isoformat(),'text':post['text'],'факты':f},ensure_ascii=False)}]}
    c=call('/v1/chat/completions',payload)['choices'][0]
    return {'reply':c['message']['content'],'finish_reason':c['finish_reason'],'examples':[e['id'] for e in chosen]}

def infer(post,library,*,thinking=False,mode='rag',split=True):
    d=direct(post)
    if d is not None:
        return {'reply':json.dumps(d,ensure_ascii=False),'finish_reason':'stop','route':'deterministic','segment_count':0}
    from scripts.qwen_evidence_v4 import infer as v4
    result=v4(post,library,generate=infer_fragment,thinking=thinking,mode=mode,split=split)
    result['route']='qwen'
    return result

def replay(post,raw):
    d=direct(post)
    if d is not None:return d,['strict deterministic route']
    return repair(post,raw)
