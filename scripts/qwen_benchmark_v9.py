"""Paired development pilot, NOT a certification. No schedule writes."""
import argparse,hashlib,json,math,resource,time
from pathlib import Path
from scripts import qwen_v9 as v9,qwen_v8 as v8,qwen_v71 as v71
from scripts.qwen_v4_benchmark import safe_score,summarize
from scripts.qwen_link_metrics import field_counts
ROOT=Path('tests/fixtures')
FIXTURES=['qwen_dev50_2024.json','qwen_v62_new40.json','qwen_v7_new30.json']
MODES=['baseline','rules','v8','schema','qa','combined','hybrid']
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def hashkey(c):return hashlib.sha256(('v9-pilot-20261212:'+str(c['id'])).encode()).hexdigest()
def cohort(full=False):
    cases=[c for f in FIXTURES for c in read(ROOT/f)['cases']]
    assert len(cases)==len({c['id'] for c in cases})==112
    if full:return sorted(cases,key=hashkey)
    # Frozen selection before running any V9 predictions. No cherry picking.
    return sorted([c for status,n in [('изменение',8),('нет замены',2),('неуточненное изменение',2)]
                   for c in sorted([x for x in cases if x['expected']['статус']==status],key=hashkey)[:n]],key=hashkey)
def interval(k,n):
    if not n:return None
    z=1.959963984540054;p=k/n;d=1+z*z/n
    mid=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0,mid-h),min(1,mid+h)]
def summarize_rows(rows):
    counts=summarize(rows,'exact')
    for item in counts.values():item['wilson95']=interval(item['correct'],item['total'])
    b=sum(r['exact'] and not r['rules_exact'] for r in rows)
    c=sum(r['rules_exact'] and not r['exact'] for r in rows)
    p=min(1.,2*sum(math.comb(b+c,i) for i in range(min(b,c)+1))/2**(b+c))
    return {'counts':counts,'exact':sum(r['exact'] for r in rows),'total':len(rows),
            'gained':b,'regressed':c,'mcnemar_exact_p':p,
            'abstained_or_unrepresentable':sum(r['result'].get('finish_reason')!='stop' for r in rows),
            'seconds':sum(r['seconds'] for r in rows),'peak_runner_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'application_precision':None,'application_recall':None}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=MODES,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--full',action='store_true')
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--prompt',type=Path)
    a=p.parse_args()
    cases=cohort(a.full); ids={c['id'] for c in cohort(True)}
    library=[e for e in read(ROOT/'qwen_library_v71.json')['examples'] if e['id'] not in ids]
    snapshots=[read(ROOT/'qwen_context_20261127.json')]
    rows=[]
    def save():
        a.output.write_text(json.dumps({'scope':'known development legacy projection only','mode':a.mode,'seed':a.seed,
                 'prompt':a.prompt.read_text() if a.prompt else v9.PROMPT,
                 'cohort_ids':[c['id'] for c in cases],'fixture_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in FIXTURES},
                 'summary':summarize_rows(rows),'rows':rows},ensure_ascii=False,indent=2))
    for c in cases:
        post={k:c[k] for k in ('id','date','edited','text') if k in c}
        start=time.monotonic()
        try:
            rules=v8.infer(post,use_excel=False,use_qwen=False)
            if a.mode=='rules':r=rules
            elif a.mode=='baseline':
                raw,base=v71.baseline_info(post)
                r={'reply':json.dumps(base,ensure_ascii=False) if base else '', 'finish_reason':'stop' if base else 'review','baseline_raw':raw}
                # Raw parser is not necessarily JSON serializable; preserve repr.
                r['baseline_raw']=repr(raw)
            elif a.mode=='v8':r=v8.infer(post,library=library,snapshots=snapshots,use_excel=True,use_qwen=True,use_examples=True)
            else:r=v9.infer(post,a.mode,library=library,snapshots=snapshots,seed=a.seed,**({'prompt':a.prompt.read_text()} if a.prompt else {}))
        except Exception as e:
            r={'finish_reason':'review','reply':'','error':repr(e)}
            rules={'finish_reason':'review','reply':''}
        row={'id':c['id'],'status':c['expected']['статус'],'source':post,'expected':c['expected'],
             'unsupported':bool(c.get('unsupported')),'exact':safe_score(c,r),'rules_exact':safe_score(c,rules),
             'seconds':round(time.monotonic()-start,4),'result':r}
        try:row['fields']=field_counts(c,r['reply'])
        except Exception as e:row['field_error']=repr(e)
        rows.append(row);save()
        print('V9_ROW',c['id'],row['exact'],r.get('error',''),flush=True)
    print('V9_SUMMARY',json.dumps(summarize_rows(rows),ensure_ascii=False),flush=True)
if __name__=='__main__':main()
