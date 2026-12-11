"""Paired development or genuinely disjoint labeled benchmark. Never deploy."""
import argparse,json,time,resource
from pathlib import Path
from scripts import qwen_v8 as v8
from scripts import qwen_v71 as v71
from scripts.qwen_v4_benchmark import safe_score,summarize
from scripts.qwen_link_metrics import field_counts

MODES={'rules':(False,False,False),'excel':(True,False,False),
       'qwen':(False,True,False),'full':(True,True,True)}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--fixture',type=Path,action='append',required=True)
    p.add_argument('--mode',choices=MODES,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--snapshot',type=Path,action='append',default=[])
    p.add_argument('--library',type=Path,default=Path('tests/fixtures/qwen_library_v71.json'))
    p.add_argument('--minimum',type=int,default=1)
    a=p.parse_args()
    cases=[c for f in a.fixture for c in json.loads(f.read_text())['cases']]
    if len(cases)<a.minimum or len({c['id'] for c in cases})!=len(cases):
        raise ValueError('insufficient or duplicate evaluation cases')
    ids={c['id'] for c in cases}
    library=[e for e in json.loads(a.library.read_text())['examples'] if e['id'] not in ids and v71.valid(e,e['expected'])]
    snapshots=[json.loads(f.read_text()) for f in a.snapshot]
    excel,qwen,examples=MODES[a.mode]
    rows=[]
    for c in cases:
        t=time.monotonic()
        post={k:c[k] for k in ('id','date','edited','text') if k in c}
        try:r=v8.infer(post,library=library,snapshots=snapshots,use_excel=excel,use_qwen=qwen,use_examples=examples)
        except Exception as e:r={'finish_reason':'review','reply':'','route':'error','model_calls':0,'error':str(e)}
        seconds=time.monotonic()-t
        prior=v71.infer(post,offline=True)
        row={'id':c['id'],'status':c['expected']['статус'],'exact':safe_score(c,r),
             'prior_exact':safe_score(c,prior),'unsupported':bool(c.get('unsupported')),
             'route':r['route'],'model_calls':r['model_calls'],'seconds':round(seconds,4),
             'reply':r['reply'],'question':r.get('question'),'meta':r.get('model_meta',{}),
             'excel_status':r.get('excel_context',{}).get('status'),
             'fields':field_counts(c,r['reply']),'error':r.get('error')}
        rows.append(row)
        a.output.write_text(json.dumps({'mode':a.mode,'rows':rows},ensure_ascii=False,indent=2))
    report={'mode':a.mode,'total':len(rows),'exact':summarize(rows,'exact'),
            'prior':summarize(rows,'prior_exact'),'regressed':[r['id'] for r in rows if r['prior_exact'] and not r['exact']],
            'gained':[r['id'] for r in rows if r['exact'] and not r['prior_exact']],
            'model_calls':sum(r['model_calls'] for r in rows),'questions':sum(r['question'] is not None for r in rows),
            'seconds':sum(r['seconds'] for r in rows),'process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'historical_context_available':sum(r['excel_status']=='available' for r in rows),
            'usage':[r['meta'].get('usage',{}) for r in rows if r['model_calls']],
            'application_precision':None,'note':'legacy semantics only; runner process RSS excludes model server; no application validation'}
    print('V8_SUMMARY',json.dumps(report,ensure_ascii=False),flush=True)
    if report['regressed']:raise SystemExit('Regression detected')
if __name__=='__main__':main()
