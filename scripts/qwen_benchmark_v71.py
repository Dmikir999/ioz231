"""Run one predeclared V7 mode; legacy exact metric stays comparable."""
import argparse,json,time
from pathlib import Path
from scripts.qwen_v71 import infer
from scripts.qwen_link_metrics import field_counts
from scripts.qwen_choice_v6 import infer as v6_infer
from scripts.qwen_dev50_v3 import baseline
from scripts.qwen_v4_benchmark import safe_score,summarize
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--fixture',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--mode',choices=['offline','legacy','reverse','improved','thinking','v6'],required=True)
    p.add_argument('--shards',type=int,default=1);p.add_argument('--shard',type=int,default=0)
    p.add_argument('--snapshot',type=Path,action='append',default=[])
    p.add_argument('--library',type=Path,help='Optional expanded development library; do not use on its own evaluation IDs')
    a=p.parse_args()
    cases=json.loads(a.fixture.read_text())['cases']
    # Previous archive labels are development-only; never add evaluation cases.
    library=json.loads(Path('tests/fixtures/qwen_library_v3.json').read_text())['examples']
    library+= [c for c in json.loads(Path('tests/fixtures/qwen_dev50_2024.json').read_text())['cases'] if not c.get('unsupported')]
    if a.library:library=json.loads(a.library.read_text())['examples']
    from scripts.qwen_v71 import valid
    excluded={c['id'] for c in cases}
    library=list({x['id']:x for x in library if x['id'] not in excluded and valid(x,x['expected'])}.values())
    print('V71_LIBRARY',json.dumps({'used':len(library),'expanded':bool(a.library),'excluded_eval_ids':len(excluded)},ensure_ascii=False),flush=True)
    snapshots=[json.loads(path.read_text()) for path in a.snapshot]
    rows=[]
    for c in cases[a.shard::a.shards]:
        post={k:c[k] for k in ('id','date','edited','text') if k in c}
        start=time.monotonic()
        try:
            r=v6_infer(post,snapshots=snapshots) if a.mode=='v6' else infer(post,library=library,snapshots=snapshots,mode='improved' if a.mode=='offline' else a.mode,offline=a.mode=='offline')
        except Exception as e:r={'finish_reason':'review','reply':'','route':'error','model_calls':0,'error':type(e).__name__+': '+str(e)[:200]}
        row={'id':c['id'],'status':c['expected']['статус'],'exact':safe_score(c,r),'model_calls':r.get('model_calls',0),'route':r.get('route',r['finish_reason']),'seconds':round(time.monotonic()-start,3),'reply':r['reply'],'rich':r.get('rich'),'meta':r.get('model_meta',{}),'candidate_count':len(r.get('candidates',[])),'reason':r.get('reason'),'unsupported':bool(c.get('unsupported')),'fields':field_counts(c,r['reply'])}
        try:row['baseline_projection']=safe_score(c,{'finish_reason':'stop','reply':json.dumps(baseline(post),ensure_ascii=False)})
        except Exception:row['baseline_projection']=False
        row['oracle']=any(safe_score(c,{'finish_reason':'stop','reply':json.dumps(x,ensure_ascii=False)}) for x in r.get('candidates',[]))
        rows.append(row);a.output.write_text(json.dumps({'mode':a.mode,'rows':rows},ensure_ascii=False,indent=2))
        print('V7_ROW',json.dumps(row,ensure_ascii=False),flush=True)
    from collections import Counter
    totals={}
    for r in rows:
        for field,count in r['fields'].items():totals.setdefault(field,Counter()).update(count)
    print('V71_FIELDS',json.dumps(totals,ensure_ascii=False),flush=True)
    print('V7_SUMMARY',json.dumps({'mode':a.mode,'total':len(rows),'exact':summarize(rows,'exact'),'oracle':summarize(rows,'oracle'),'baseline_projection':summarize(rows,'baseline_projection'),'model_calls':sum(r['model_calls'] for r in rows),'rich':sum(r['rich'] is not None for r in rows),'review':sum(not r['reply'] for r in rows)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
