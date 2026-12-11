"""Frozen 2025 paired evaluation; no tuning, writes or application."""
import argparse,json,time
from pathlib import Path
from scripts.qwen_semantic_v2 import score,canonical
from scripts.qwen_semantic_v3 import infer as v3
from scripts.qwen_evidence_v4 import infer as v4
from scripts.qwen_constrained_v5 import infer as v5
from scripts.qwen_dev50_v3 import baseline
from scripts.qwen_v4_benchmark import safe_score,summarize

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--shard',type=int,required=True)
    p.add_argument('--shards',type=int,default=5)
    p.add_argument('--version',choices=['v3','v4','v5'],required=True)
    a=p.parse_args()
    root=Path('tests/fixtures')
    cases=json.loads((root/'qwen_frozen_2025_20.json').read_text())['cases']
    examples=json.loads((root/'qwen_library_v3.json').read_text())['examples']
    assert len(cases)==20 and len({c['id'] for c in cases})==20
    assert not {c['id'] for c in cases}&{e['id'] for e in examples}
    rows=[]
    for c in cases[a.shard::a.shards]:
        row={'id':c['id'],'status':c['expected']['статус'],'unsupported':bool(c.get('unsupported')),'exact':False}
        start=time.monotonic()
        try:
            raw={'v3':v3,'v4':v4,'v5':v5}[a.version](c,examples)
            row.update(raw)
            if a.version=='v3':raw=dict(raw,reply=raw.get('repaired_reply',raw['reply']))
            row['exact']=safe_score(c,raw)
        except Exception as e:row['error']=type(e).__name__+': '+str(e)[:300]
        try:row['baseline_projection_exact']=safe_score(c,{'finish_reason':'stop','reply':json.dumps(baseline(c),ensure_ascii=False)})
        except Exception:row['baseline_projection_exact']=False
        row['seconds']=round(time.monotonic()-start,3)
        rows.append(row)
        a.output.write_text(json.dumps({'version':a.version,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
        print('FROZEN_ROW',json.dumps(row,ensure_ascii=False),flush=True)
    print('FROZEN_SUMMARY',json.dumps({'version':a.version,'shard':a.shard,'exact':summarize(rows,'exact'),'baseline_projection':summarize(rows,'baseline_projection_exact')},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
