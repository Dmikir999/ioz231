"""Random development sample; no writes to the timetable; no independent certification."""
import argparse,hashlib,json,time,math
from pathlib import Path
from scripts import qwen_vk_meaning as m,qwen_v8 as v8
from scripts.qwen_v4_benchmark import safe_score
from scripts.qwen_benchmark_v9 import interval
FIXTURE=Path('tests/fixtures/qwen_vk_random20.json')
def exact(c,r):
    return bool(c['expected'] is not None and c['certainty']=='text_only' and safe_score(c,r))
def category(c,r):
    if c['category']=='unavailable':return False
    s=(r.get('meaning') or {}).get('status')
    if s is None:
        try:s=json.loads(r.get('reply',''))['статус']
        except (ValueError,TypeError,KeyError):return False
    return s in {'concrete':['изменение','смешанное'],'negative':['нет замены'],'notice':['неуточненное изменение']}[c['category']]
def report(rows):
    out={}
    for mode in ('rules','meaning','hybrid'):
        def rate(xs,k):
            n=len(xs);v=sum(r[mode+'_'+k] for r in xs)
            return {'correct':v,'total':n,'rate':v/n if n else None,'wilson95':interval(v,n)}
        concrete=[r for r in rows if r['category']=='concrete']
        comparable=[r for r in concrete if r['legacy_comparable']]
        gains=sum(r[mode+'_exact'] and not r['rules_exact'] for r in rows)
        losses=sum(r['rules_exact'] and not r[mode+'_exact'] for r in rows)
        n=gains+losses
        out[mode]={'all_conservative_legacy':rate(rows,'exact'),'concrete_conservative_legacy':rate(concrete,'exact'),'concrete_representable_legacy':rate(comparable,'exact'),'negative':rate([r for r in rows if r['category']=='negative'],'category'),'category_all':rate(rows,'category'),'gained':gains,'regressed':losses,'mcnemar_exact_p':min(1,2*sum(math.comb(n,i) for i in range(min(gains,losses)+1))/2**n),'review':sum(r[mode]['finish_reason']!='stop' for r in rows),'seconds':sum(r[mode+'_seconds'] for r in rows)}
    return out
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seed',type=int,default=42)
    a=p.parse_args()
    cases=json.loads(FIXTURE.read_bytes())['cases'];rows=[]
    assert len(cases)==len({c['id'] for c in cases})==20
    def save():
        a.output.write_text(json.dumps({'scope':'random development sample; provisional source-read labels; legacy comparator is incomplete; unknown and unrepresentable count as unconfirmed, not successes','seed':a.seed,'fixture_sha256':hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),'summary':report(rows),'rows':rows},ensure_ascii=False,indent=2))
    for c in cases:
        post={k:c[k] for k in ('id','date','edited','text')}
        t=time.monotonic()
        try:b=v8.infer(post,use_excel=False,use_qwen=False)
        except Exception as e:b={'finish_reason':'review','reply':'','error':repr(e)}
        bt=time.monotonic()-t
        t=time.monotonic()
        if c['category']=='unavailable':
            r={'finish_reason':'review','reply':'','model_calls':0,'error':'archived text unavailable'}
        else:
            r=m.infer(post,seed=a.seed)
        rt=time.monotonic()-t
        h=m.hybrid(post,r,baseline=b)
        if c['category']=='unavailable':h=r
        row={'id':c['id'],'category':c['category'],'certainty':c['certainty'],'legacy_comparable':c['expected'] is not None and c['certainty']=='text_only','source':post,'expected':c['expected'],'limitations':c['limitations'],'rules':b,'meaning':r,'hybrid':h,'rules_seconds':bt,'meaning_seconds':rt,'hybrid_seconds':bt+(rt if h.get('route')!='deterministic' else 0)}
        for name,value in [('rules',b),('meaning',r),('hybrid',h)]:
            row[name+'_exact']=exact(c,value);row[name+'_category']=category(c,value)
        rows.append(row);save()
        print('VK_RANDOM_ROW',c['id'],row['rules_exact'],row['meaning_exact'],row['hybrid_exact'],row['meaning_category'],r.get('error',''),flush=True)
    print('VK_RANDOM_SUMMARY',json.dumps(report(rows),ensure_ascii=False),flush=True)
if __name__=='__main__':main()
