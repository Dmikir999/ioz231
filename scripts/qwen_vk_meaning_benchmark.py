"""Matched VK-only comparison, never certifies production or independent accuracy."""
import argparse,hashlib,json,time,resource
from pathlib import Path
from scripts import qwen_vk_meaning as m, qwen_v8 as v8
from scripts.qwen_benchmark_v9 import cohort,summarize_rows,ROOT
from scripts.qwen_v4_benchmark import safe_score

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--full',action='store_true')
    a=p.parse_args()
    cases=cohort(a.full)
    rows=[]
    def summary(key):
        return summarize_rows([dict(r,exact=r[key],result=r['meaning_result'] if key=='meaning_exact' else r['hybrid_result']) for r in rows])
    def save():
        a.output.write_text(json.dumps({'scope':'known development, legacy semantic projection only; no schedule application','seed':a.seed,'prompt':m.PROMPT,'model':m.MODEL,'cohort_ids':[c['id'] for c in cases],'cohort_sha256':hashlib.sha256(json.dumps(cases,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'meaning':summary('meaning_exact'),'hybrid':summary('hybrid_exact'),'rows':rows},ensure_ascii=False,indent=2))
    for c in cases:
        post={k:c[k] for k in ('id','date','edited','text') if k in c}
        t=time.monotonic()
        base=v8.infer(post,use_excel=False,use_qwen=False)
        baseline_seconds=time.monotonic()-t
        t=time.monotonic()
        result=m.infer(post,seed=a.seed)
        elapsed=time.monotonic()-t
        h=m.hybrid(post,result,baseline=base)
        r={'id':c['id'],'status':c['expected']['статус'],'source':post,'expected':c['expected'],'unsupported':bool(c.get('unsupported')),
           'rules_exact':safe_score(c,base),'meaning_exact':safe_score(c,result),'hybrid_exact':safe_score(c,h),
           'seconds':elapsed,'baseline_seconds':baseline_seconds,'meaning_result':result,'hybrid_result':h,'baseline':base}
        rows.append(r);save()
        print('VK_MEANING_ROW',c['id'],r['rules_exact'],r['meaning_exact'],r['hybrid_exact'],result.get('error',''),flush=True)
    print('VK_MEANING_SUMMARY',json.dumps({'meaning':summary('meaning_exact'),'hybrid':summary('hybrid_exact'),'model_calls':len(rows),'model_input_keys':['text','published'],'fallback_calls':sum(r['hybrid_result']['route']!='deterministic' for r in rows)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
