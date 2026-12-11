"""Paired V6 development and frozen smoke; no deployment or tuning."""
import argparse,json,time
from pathlib import Path
from scripts.qwen_choice_v6 import infer,candidate_oracle,source_post
from scripts.qwen_v4_benchmark import safe_score,summarize
from scripts.qwen_dev50_v3 import baseline

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--fixture',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--shard',type=int,default=0)
    p.add_argument('--shards',type=int,default=1)
    p.add_argument('--offline',action='store_true')
    p.add_argument('--snapshot',type=Path,action='append',default=[])
    a=p.parse_args()
    cases=json.loads(a.fixture.read_text())['cases']
    assert len({c['id'] for c in cases})==len(cases)
    snapshots=[json.loads(path.read_text()) for path in a.snapshot]
    rows=[]
    for c in cases[a.shard::a.shards]:
        start=time.monotonic(); post=source_post(c)
        r=infer(post,snapshots=snapshots,**({'selector':None} if a.offline else {}))
        row={'id':c['id'],'status':c['expected']['статус'],'exact':safe_score(c,r),
             'oracle':any(safe_score(c,{'finish_reason':'stop','reply':json.dumps(x,ensure_ascii=False)}) for x in candidate_oracle(r)),
             'model_calls':r['model_calls'],'route':r['finish_reason'],'seconds':round(time.monotonic()-start,3),
             'segments':r['segments'],'reply':r['reply'],'excel_screen':r['excel_screen']}
        try:row['baseline_projection']=safe_score(c,{'finish_reason':'stop','reply':json.dumps(baseline(post),ensure_ascii=False)})
        except Exception:row['baseline_projection']=False
        rows.append(row)
        a.output.write_text(json.dumps({'rows':rows},ensure_ascii=False,indent=2))
        print('V6_ROW',json.dumps(row,ensure_ascii=False),flush=True)
    print('V6_SUMMARY',json.dumps({'total':len(rows),'exact':summarize(rows,'exact'),'oracle':summarize(rows,'oracle'),
        'baseline_projection':summarize(rows,'baseline_projection'),'model_calls':sum(r['model_calls'] for r in rows),
        'review':sum(r['route']!='stop' for r in rows)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
