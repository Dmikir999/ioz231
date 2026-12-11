"""V9 evidence-alignment ablation; not a new parser or a deployment.
No fuzzy matching, no guessed facts, no semantic role rewriting."""
import argparse,copy,json,re
from pathlib import Path
from scripts import qwen_v9 as v9
from scripts.qwen_v4_benchmark import safe_score
from scripts.qwen_benchmark_v9 import cohort,interval
from scripts.qwen_link_metrics import field_counts

DASH=r'[-‐‑‒–—−]'
TAG=re.compile(r'#[А-ЯЁA-Z]+[_-]\d+(?:\.\d+)?[а-яa-z]*',re.I)
WEEKDAY=re.compile(r'(?<!\w)с(?:о)?\s+(?=сред[ыауе]\b)',re.I)
def align(text,quote):
    if not isinstance(quote,str) or not quote.strip():raise ValueError('empty quote')
    if quote in text:return quote
    # Formatting equivalence only: whitespace, dashes, letter case,
    # and the equivalent prepositions с/со before среды. No number,
    # name, date, room, inflection or content changes.
    chunks=[];start=0
    for m in WEEKDAY.finditer(quote):
        chunks.append(pattern(quote[start:m.start()]))
        chunks.append(r'(?<!\w)с(?:о)?\s+')
        start=m.end()
    chunks.append(pattern(quote[start:]))
    matches=list(re.finditer(''.join(chunks),text,re.I))
    if len(matches)!=1:raise ValueError('nonliteral evidence or nonunique normalized quote')
    return matches[0].group()
def pattern(s):
    out=[]
    for part in re.findall(r'\s+|[-‐‑‒–—−]|[^\s\-‐‑‒–—−]+',s):
        out.append(r'\s+' if part.isspace() else DASH if len(part)==1 and re.fullmatch(DASH,part) else re.escape(part))
    return ''.join(out)

def unique_header(post):
    text=post['text'];matches=list(TAG.finditer(text))
    if not matches:return None
    m=matches[0]
    prefix=re.sub(r'\b(?:внимание|уточнение)\b','',text[:m.start()],flags=re.I)
    if re.search(r'\w',prefix):return None
    if re.search(r'весь\s+институт|все\s+групп|всех\s+групп|кроме|за\s+исключением',text,re.I):return None
    group_values=v9.old.literal_inventory(post).get('группы',[])
    tag_values=v9.old.literal_inventory(dict(post,text=m.group())).get('группы',[])
    if len(set(group_values))==1 and set(group_values)==set(tag_values):return m.group()
    return None

def repair_answer(post,answer,*,formatting=True,scope=True):
    """Return original exact source quotes and an audit log. No role/type changes."""
    out=copy.deepcopy(answer);changes=[]
    for i,e in enumerate(out['events']):
        if formatting:
            q=e['trigger'];a=align(post['text'],q)
            if a!=q:changes.append({'event':i,'field':'trigger','from':q,'to':a})
            e['trigger']=a
        args=[]
        for a in e['arguments']:
            q=a['quote']
            # Empty optional argument encodes absence, not positive evidence.
            if formatting and isinstance(q,str) and not q.strip():
                changes.append({'event':i,'field':a['role'],'action':'empty_optional_removed'})
                continue
            if formatting:
                literal=align(post['text'],q)
                if literal!=q:changes.append({'event':i,'field':a['role'],'from':q,'to':literal})
                a['quote']=literal
            args.append(a)
        if scope and out['status']=='изменение' and e['type'] in v9.TYPES[:8] and not any(a['role'] in ('группы','охват','условие') for a in args):
            header=unique_header(post)
            if header:
                args.append({'role':'группы','quote':header})
                changes.append({'event':i,'field':'группы','action':'explicit_unique_header','quote':header})
        e['arguments']=args
    return out,changes

def replay(post,result,mode):
    """Do not bypass a failed detection or change its event count."""
    if mode=='original':return result,[]
    if result.get('route')=='deterministic':return result,[]
    if not result.get('raw') or any(r.get('finish_reason')!='stop' for r in result['raw']):return result,[]
    try:
        raw=[json.loads(r['reply']) for r in result['raw']]
        if len(raw)==2:
            a,b=raw
            if a['status']!=b['status'] or [(e['type'],e['trigger']) for e in a['events']]!=[(e['type'],e['trigger']) for e in b['events']]:return result,[]
            v9.decode(post,a,True)
        answer,changes=repair_answer(post,raw[-1],formatting=mode in ('format','both'),scope=mode in ('scope','both'))
        rich=v9.decode(post,answer);legacy=v9.project(post,rich)
        if legacy is None:return result,changes
        return dict(result,rich=rich,reply=json.dumps(legacy,ensure_ascii=False),finish_reason='stop',error=None),changes
    except (ValueError,TypeError,AttributeError,KeyError):return result,[]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--artifact',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    saved=json.loads(a.artifact.read_text());cases={c['id']:c for c in cohort()}
    assert set(cases)=={r['id'] for r in saved['rows']}
    results=[]
    for mode in ('original','format','scope','both'):
        rows=[]
        for row in saved['rows']:
            c=cases[row['id']];post={k:c[k] for k in ('id','date','edited','text') if k in c}
            assert row['source']==post and row['expected']==c['expected']
            r,changes=replay(post,row['result'],mode)
            exact=safe_score(c,r)
            assert mode!='original' or exact==row['exact']
            rows.append({'id':c['id'],'status':c['expected']['статус'],'exact':exact,'old_exact':row['exact'],'rules_exact':row['rules_exact'],'changes':changes,'source':post,'expected':c['expected'],'raw':row['result'],'result':r})
        concrete=[r for r in rows if r['status']=='изменение'];k=sum(r['exact'] for r in concrete)
        report={'mode':mode,'concrete':[k,len(concrete)],'wilson95':interval(k,len(concrete)),'all':[sum(r['exact'] for r in rows),len(rows)],'gained':[r['id'] for r in rows if r['exact'] and not r['old_exact']],'regressed':[r['id'] for r in rows if r['old_exact'] and not r['exact']],'vs_rules_gained':[r['id'] for r in rows if r['exact'] and not r['rules_exact']],'vs_rules_regressed':[r['id'] for r in rows if r['rules_exact'] and not r['exact']]}
        results.append({'summary':report,'rows':rows})
        print('V9_ALIGNMENT',json.dumps(report,ensure_ascii=False),flush=True)
    a.output.write_text(json.dumps({'scope':'post-hoc development replay only','input_mode':saved['mode'],'results':results},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
