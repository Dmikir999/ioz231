"""V4 paired development replay and live inference; never publish."""
import argparse,json,time
from pathlib import Path
from collections import Counter
from scripts.qwen_semantic_v2 import score
from scripts.qwen_evidence_v4 import sections
from scripts.qwen_constrained_v5 import infer,replay as repair
from scripts.qwen_dev50_v3 import baseline

ROOT=Path('tests/fixtures')
def read(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
def safe_score(c,raw):
    if c.get('unsupported'):return False
    try:return bool(score(c,c['expected'],raw))
    except (ValueError,TypeError,KeyError,AttributeError):return False

def summarize(rows,field):
    result={}
    for status in sorted({r['status'] for r in rows}):
        rr=[r for r in rows if r['status']==status]
        result[status]={'correct':sum(bool(r.get(field)) for r in rr),'total':len(rr)}
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--shard',type=int,default=0)
    p.add_argument('--shards',type=int,default=1)
    p.add_argument('--mode',choices=['replay','rag','fixed','thinking','unsplit'],default='replay')
    a=p.parse_args()
    cases=read('qwen_dev50_2024.json')['cases']
    examples=read('qwen_library_v3.json')['examples']
    stored={x['id']:x for x in read('qwen_v3_replay.json')['rows']}
    assert len(cases)==len(stored)==50 and {c['id'] for c in cases}==set(stored)
    assert not set(stored)&{e['id'] for e in examples}
    rows=[]
    for c in cases[a.shard::a.shards]:
        old=stored[c['id']]
        row={'id':c['id'],'status':c['expected']['статус'],'v3_exact':safe_score(c,old),'unsupported':bool(c.get('unsupported'))}
        start=time.monotonic()
        try:
            if a.mode=='replay':
                fixed,changes=repair(c,json.loads(old['reply']))
                raw={'reply':json.dumps(fixed,ensure_ascii=False),'finish_reason':old['finish_reason'],'corrections':changes,'segment_count':len(sections(c))}
            else:
                raw=infer(c,examples,thinking=a.mode=='thinking',mode='fixed' if a.mode=='fixed' else 'rag',split=a.mode!='unsplit')
            row.update(raw)
            row['exact']=safe_score(c,raw)
            row['raw_exact']=safe_score(c,dict(raw,reply=raw.get('raw_reply',old['reply'])))
        except Exception as e:
            row.update(exact=False,error=type(e).__name__+': '+str(e)[:300])
        try:row['baseline_projection_exact']=safe_score(c,{'finish_reason':'stop','reply':json.dumps(baseline(c),ensure_ascii=False)})
        except Exception:row['baseline_projection_exact']=False
        row['seconds']=round(time.monotonic()-start,3)
        rows.append(row)
        a.output.write_text(json.dumps({'mode':a.mode,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
        print('V5_ROW',json.dumps(row,ensure_ascii=False),flush=True)
    print('V5_SUMMARY',json.dumps({'mode':a.mode,'shard':a.shard,'v3':summarize(rows,'v3_exact'),'v5':summarize(rows,'exact'),'corrected':sum(r.get('exact',False) and not r['v3_exact'] for r in rows),'regressed':sum(r['v3_exact'] and not r.get('exact',False) for r in rows)},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
