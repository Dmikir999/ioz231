"""Read-only development comparison of retrieved examples and fixed prompts."""
import argparse, json, re, time
from pathlib import Path
from collections import Counter
from math import sqrt
from scripts.qwen_diagnostics import INSTRUCTION, FIELDS, schema, call, project_expected, signature, MODEL

def features(s):
    s=s.lower().replace('ё','е')
    s=re.sub(r'#?[а-я]{2,12}[-_]\d{1,3}[а-я]?', ' GROUP ',s)
    s=re.sub(r'\d+(?:[.:]\d+)*',' NUM ',s)
    s=re.sub(r'\b[ivx]+\b',' PAIR ',s)
    return Counter(re.findall(r'\w+',s))

def similarity(a,b):
    a,b=features(a),features(b)
    den=sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values()))
    return sum(v*b[k] for k,v in a.items())/den if den else 0

def retrieve(post, examples, k=2):
    # All examples predate the development probe. Exact normalized duplicates
    # excluded; near-duplicate clusters must be addressed before holdout use.
    pool=[e for e in examples if e['id']!=post['id'] and e['text'].strip()!=post['text'].strip()]
    return sorted(pool,key=lambda e:(-similarity(post['text'],e['text']),e['id']))[:k]

def run(post,examples):
    selected=retrieve(post,examples)
    prompt=INSTRUCTION+'\nОтвет только JSON с массивом "операции". Поля: '+', '.join(FIELDS)+'. Неуказанные значения — "" или [].'
    for e in selected:
        prompt+='\nИсторический пример (не факты нового объявления):\n'+e['text']+'\n'+json.dumps({'операции':e['operations']},ensure_ascii=False)
    payload={'model':MODEL,'temperature':0,'seed':42,'max_tokens':650,
         'response_format':{'type':'json_object','schema':schema()},
         'messages':[{'role':'system','content':prompt},{'role':'user','content':post['text']}]}
    response=call('/v1/chat/completions',payload)
    c=response['choices'][0]
    return c['message']['content'],c['finish_reason'],[e['id'] for e in selected]

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
    examples=json.loads(Path('tests/fixtures/qwen_rag_examples.json').read_text())['examples']
    report={'scope':'development only, restricted schema; no production writes','rows':[]}
    for c in cases:
        if c['post']['id'] not in (20505,20383,20384,19869): continue
        start=time.monotonic()
        row={'id':c['post']['id'],'expected':project_expected(c['expected']),'exact':False}
        try:
            row['reply'],row['finish_reason'],row['retrieved']=run(c['post'],examples)
            row['exact']=row['finish_reason']=='stop' and signature(json.loads(row['reply'])['операции'])==signature(row['expected'])
        except Exception as e: row['error']=type(e).__name__+': '+str(e)[:200]
        row['seconds']=round(time.monotonic()-start,2)
        report['rows'].append(row)
        a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print('RAG',json.dumps(row,ensure_ascii=False),flush=True)
    print('RAG_SUMMARY',sum(r['exact'] for r in report['rows']),len(report['rows']),flush=True)
if __name__=='__main__':main()
