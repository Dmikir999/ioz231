"""GEPA pilot: optimizes the existing V9 schema prompt, no paid inference, no holdout.
Native GEPA is used so the V9 grammar and scoring remain unchanged; DSPy wrapper is optional.
Only exposed development data is allowed here. Not final semantic validation."""
import argparse,json,hashlib,time
from pathlib import Path
from scripts import qwen_v9 as v9
from scripts.qwen_benchmark_v9 import cohort,hashkey,interval
from scripts.qwen_v4_benchmark import safe_score

def split():
    pilot={c['id'] for c in cohort()}
    cases=[c for c in cohort(True) if c['id'] not in pilot]
    # Fixed disjoint development subsets; no new final holdout is read.
    train=[];val=[]
    for status,n,m in [('изменение',6,4),('нет замены',2,1),('неуточненное изменение',2,1)]:
        rows=[c for c in cases if c['expected']['статус']==status]
        train.extend(rows[:n]);val.extend(rows[n:n+m])
    assert not {c['id'] for c in train}&{c['id'] for c in val}
    return train,val
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--budget',type=int,default=40)
    p.add_argument('--reflector',choices=['direct','dspy'],default='direct')
    a=p.parse_args()
    from gepa.optimize_anything import optimize_anything,GEPAConfig,EngineConfig,ReflectionConfig
    a.out.mkdir(parents=True,exist_ok=True)
    train,val=split()
    (a.out/'split.json').write_text(json.dumps({'train':train,'validation':val,'scope':'exposed legacy development only'},ensure_ascii=False,indent=2))
    if a.reflector=='dspy':
        import dspy
        lm=dspy.LM('openai/'+v9.MODEL,api_base='http://127.0.0.1:8089/v1',api_key='local-only',temperature=0.2,max_tokens=1600,cache=False)
        def reflect(prompt):return lm(prompt=prompt)[0]
    else:
        def reflect(prompt):
            r=v9.call('/v1/chat/completions',{'model':v9.MODEL,'temperature':0.2,'seed':42,'max_tokens':1600,'chat_template_kwargs':{'enable_thinking':False},'messages':[{'role':'user','content':prompt}]})
            return r['choices'][0]['message']['content']
    def reflection(prompt):
        # Record all proposals including failed ones; never call an external model.
        out=reflect(prompt)
        with (a.out/'reflection.jsonl').open('a') as f:f.write(json.dumps({'prompt':prompt,'answer':out},ensure_ascii=False)+'\n')
        return out
    def evaluate(candidate,example):
        t=time.monotonic()
        if type(candidate) is not str or len(candidate)>12000:raise ValueError('bad prompt candidate')
        # Fixed invariants and exact source evidence requirements may not be optimized away.
        full=v9.PROMPT+'\nДополнительные указания (не отменяют предыдущие):\n'+candidate
        post={k:example[k] for k in ('id','date','edited','text') if k in example}
        r=v9.infer(post,'schema',prompt=full)
        score=float(safe_score(example,r))
        info={'source':post,'expected':example['expected'],'reply':r['reply'],'raw':r['raw'],'error':r.get('error'),'unsupported':bool(example.get('unsupported'))}
        with (a.out/'evaluations.jsonl').open('a') as f:
            f.write(json.dumps({'candidate':candidate,'id':example['id'],'score':score,'seconds':time.monotonic()-t,'info':info},ensure_ascii=False)+'\n')
        return score,info
    result=optimize_anything(seed_candidate='Сохраняй точные роли и локальные связи.',evaluator=evaluate,dataset=train,valset=val,
        objective='Максимизировать полную точность смыслового разбора, не формат JSON. Не добавлять факты и не пропускать события.',
        config=GEPAConfig(engine=EngineConfig(seed=42,max_metric_calls=a.budget,parallel=False,run_dir=str(a.out/'gepa')),
                          reflection=ReflectionConfig(reflection_lm=reflection)))
    best=result.best_candidate
    if isinstance(best,dict):best=best.get('current_candidate',best.get('prompt',next(iter(best.values()))))
    if type(best) is not str:raise ValueError('unexpected candidate type')
    (a.out/'optimized_prompt.txt').write_text(v9.PROMPT+'\nДополнительные указания (не отменяют предыдущие):\n'+best)
    print('GEPA_DONE',json.dumps({'train':len(train),'validation':len(val),'budget':a.budget,'prompt_sha256':hashlib.sha256((a.out/'optimized_prompt.txt').read_bytes()).hexdigest()},ensure_ascii=False))
if __name__=='__main__':main()
