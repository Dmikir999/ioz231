"""Single-model, read-only candidate extraction. No timetable writes.

Context is restricted to snapshots known before publication; no automatic
acceptance. The compact schema intentionally cannot cover all VK changes.
"""
import json, re, hashlib, argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scripts.qwen_diagnostics import schema, FIELDS, INSTRUCTION, signature, project_expected, call
from scripts.qwen_rag_benchmark import similarity
from scripts.vk_language import date_values, pair_numbers, normalize, TEACHER, BARE_TEACHER, ROOMS
from scripts.vk_scope import outside_quotes
from scripts.vk_reconcile import target_rows
from scripts.group_context import GroupContext

VERSION='single-qwen-v1'
MODEL='Qwen3.5-4B-Q4_K_M'
GROUP=re.compile(r'(?<![\w-])([А-ЯЁ]{2,12})[-_](\d{1,3}(?:\.\d+)?[мзяв]?)(?![\w.])',re.I)
KIND={'практ':'практика','практ.':'практика','лекц':'лекция','лекц.':'лекция'}
PROMPT=INSTRUCTION+'\nНе добавляй сведения из примеров или Excel, которых нет в объявлении. Сохраняй «завтра» и «сегодня» как в тексте. Контекст Excel помогает различать людей, но не является новой заменой. Если смысл сложнее доступной схемы, не угадывай.'
MOSCOW=ZoneInfo('Europe/Moscow')

def groups(text):
    return {m[1].upper()+'-'+m[2].lower() for m in GROUP.finditer(text)}
def group_value(value):
    return value.strip().lstrip('#').replace('_','-').upper()
def exact_norm(text):
    return ' '.join(re.findall(r'\w+',text.casefold().replace('ё','е').replace('_','-')))

def select_examples(post, examples, k=2, excluded=()):
    pool=[e for e in examples if e['id']!=post['id'] and e['id'] not in excluded
          and max(e['date'],e.get('edited',0))<post['date']
          and exact_norm(e['text'])!=exact_norm(post['text'])]
    return sorted(pool,key=lambda e:(-similarity(post['text'],e['text']),e['id']))[:k]

def context_rows(post,snapshots):
    """Only groups/dates written in original text, no future snapshot or edits."""
    text=outside_quotes(normalize(post['text']))
    wanted={x.upper() for x in groups(text)}
    dates=set(date_values(text,post['date']))
    rows=[]
    for s in snapshots:
        try:
            imported=datetime.fromisoformat(s['imported_at'])
            if imported.tzinfo is None or imported.timestamp()>post['date']:
                continue
            if s['group'].upper() not in wanted: continue
            for row in s['entries']:
                if row.get('group')!=s['group'] or row['date'] not in dates: continue
                rows.append({k:row.get(k,'') for k in ('id','group','date','teacher','subject','kind','time','end','room')})
        except (ValueError,TypeError,KeyError): continue
    return rows[:40]

def normalize_candidate(post,answer):
    """Reject unsupported fields; only safe formatting and date normalization.
    A validated candidate can still have wrong relations or omitted operations.
    """
    if type(answer) is not dict or set(answer)!={'операции'} or type(answer['операции']) is not list:
        raise ValueError('bad envelope')
    text=outside_quotes(normalize(post['text']))
    allowed_groups={g.upper() for g in groups(text)}
    names={m[1].casefold().replace('ё','е') for rx in (TEACHER,BARE_TEACHER) for m in rx.finditer(text)}
    dates=set(date_values(text,post['date']))
    pairs=set(pair_numbers(text))
    rooms={r.upper() for m in ROOMS.finditer(text) for r in re.findall(r'\d{3,5}[А-Яа-я]?',m[1])}
    result=[]
    if len(answer['операции'])>40:raise ValueError('too many operations')
    for o in answer['операции']:
        if type(o) is not dict or set(o)!=set(FIELDS):raise ValueError('bad fields')
        if any(type(o[k]) is not str for k in ('тип','дата','новая дата','аудитория','вид')):raise ValueError('bad string')
        if o['тип'] not in ('отмена','перенос','аудитория','назначение'):raise ValueError('bad type')
        for k in ('группы','преподаватели'):
            if type(o[k]) is not list or any(type(x) is not str or not x.strip() for x in o[k]):raise ValueError('bad list')
        g=[group_value(x) for x in o['группы']]
        if not g or len(set(g))!=len(g) or not set(g)<=allowed_groups:raise ValueError('unsupported group')
        if any(x.casefold().replace('ё','е') not in names for x in o['преподаватели']):raise ValueError('unsupported surname; resolve independently, never guess')
        if type(o['пары']) is not list or any(type(x) is not int or x not in pairs for x in o['пары']):raise ValueError('unsupported pair')
        if len(set(o['пары']))!=len(o['пары']):raise ValueError('duplicate pair')
        if o['аудитория'] and o['аудитория'].upper() not in rooms:raise ValueError('unsupported room')
        if o['тип']=='аудитория' and not o['аудитория']:raise ValueError('missing room')
        if (o['тип']=='перенос')!=bool(o['новая дата']):raise ValueError('incorrect date role')
        dd=[]
        for k in ('дата','новая дата'):
            if not o[k]:
                dd.append('');continue
            ds=date_values(o[k],post['date'])
            if len(ds)!=1 or ds[0] not in dates:raise ValueError('unsupported or ambiguous date')
            dd.append(ds[0])
        if not dd[0]:raise ValueError('missing date')
        kind=KIND.get(o['вид'].casefold(),o['вид'].casefold())
        if kind not in ('','лекция','практика'):raise ValueError('unsupported kind')
        if kind and not re.search(r'\b'+('лекц' if kind=='лекция' else 'практ'),text,re.I):raise ValueError('unsupported kind')
        result.append(dict(o,группы=g,дата=dd[0],**{'новая дата':dd[1],'вид':kind}))
    return result

def infer(post,examples,rows,*,mode='rag_context'):
    selected=select_examples(post,examples)
    prompt=PROMPT+'\nОтвет только JSON с массивом «операции», поля: '+', '.join(FIELDS)+'. Неуказанные поля пустые.'
    for e in selected:
        prompt+='\nПример (не факты нового объявления):\n'+e['text']+'\n'+json.dumps({'операции':e['operations']},ensure_ascii=False)
    user={'publication_date':datetime.fromtimestamp(post['date'],MOSCOW).date().isoformat(),'text':post['text']}
    if mode=='rag_context':user['excel_context_before_publication']=rows
    payload={'model':MODEL,'temperature':0,'seed':42,'max_tokens':650,
         'chat_template_kwargs':{'enable_thinking':False},
         'response_format':{'type':'json_object','schema':schema()},
         'messages':[{'role':'system','content':prompt},{'role':'user','content':json.dumps(user,ensure_ascii=False)}]}
    response=call('/v1/chat/completions',payload)
    c=response['choices'][0]
    if c['finish_reason']!='stop':raise ValueError('incomplete')
    return {'reply':json.loads(c['message']['content']),'examples':[e['id'] for e in selected],'usage':response.get('usage')}

def analyze(post,examples,snapshots,*,generate=infer,mode='rag_context'):
    result={'status':'shadow_only','accepted_for_application':False,'candidate':None,'error':None}
    try:
        if not post.get('text','').strip() or post.get('text_truncated') or post.get('is_deleted'):
            raise ValueError('unavailable source')
        if post.get('edited',0) and post['edited']>post['date'] and re.search(r'\b(завтра|сегодня|послезавтра)\b',post['text'],re.I):
            raise ValueError('relative date in edited post')
        rows=context_rows(post,snapshots)
        result['context_row_ids']=[r['id'] for r in rows] if mode=='rag_context' else []
        report=generate(post,examples,rows,mode=mode)
        result.update(report)
        result['candidate']=normalize_candidate(post,report['reply'])
    except Exception as e:result['error']=type(e).__name__+': '+str(e)[:200]
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
    examples=json.loads(Path('tests/fixtures/qwen_rag_examples.json').read_text())['examples']
    snapshots=[json.loads(Path('tests/fixtures/qwen_context_20261127.json').read_text())]
    out={'scope':'development only, restricted schema, no application writes','model':MODEL,'rows':[]}
    for c in cases:
        if c['post']['id'] not in (20505,20383,20384,19869):continue
        for mode in ('rag','rag_context'):
            row=analyze(c['post'],examples,snapshots,mode=mode)
            row.update(id=c['post']['id'],mode=mode,expected=project_expected(c['expected']))
            row['raw_exact']=bool(row.get('reply') is not None and signature(row['reply']['операции'])==signature(row['expected']))
            out['rows'].append(row)
            a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
            print('SINGLE',json.dumps(row,ensure_ascii=False),flush=True)
    for mode in ('rag','rag_context'):
        rows=[r for r in out['rows'] if r['mode']==mode]
        print('SINGLE_SUMMARY',mode,sum(r['raw_exact'] for r in rows),len(rows),'validated',sum(r['candidate'] is not None for r in rows),flush=True)
if __name__=='__main__':main()
