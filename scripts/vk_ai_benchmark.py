"""Bounded development smoke comparison, not held-out accuracy certification."""
import argparse
import json
import time
from pathlib import Path
from scripts.vk_ai import shadow, VERSION, MODEL
from tests.test_vk_fresh_holdout import LABELS, run

def projection(op):
    return (op['type'],'|'.join(op['groups']),'|'.join(op['teachers']),
            '|'.join(d[5:] for d in op['source_dates']),tuple(op['source_pairs']),
            '|'.join(d[5:] for d in op['destination_dates']),tuple(op['destination_pairs']),
            '|'.join(op['rooms']),tuple(op['source_times']))

def canonical(rows):
    return sorted(json.dumps(row,ensure_ascii=False) for row in rows)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit',type=int,default=3,choices=range(1,13))
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    posts=json.loads(Path('tests/vk_fresh_holdout.json').read_text())
    baseline={row['id']:row['passes'] for row in run()}
    rows=[]
    for post in posts[:args.limit]:
        start=time.monotonic()
        result=shadow(post)
        result['seconds']=round(time.monotonic()-start,2)
        result['baseline_projection_exact']=baseline[post['id']]
        candidate=result['candidate']
        result['ai_projection_exact']=bool(candidate and not candidate['review'] and
            canonical([projection(x) for x in candidate['operations']])==canonical(LABELS[post['id']]))
        rows.append(result)
        print('post',post['id'],result['status'],result['seconds'],result.get('error',''),flush=True)
        args.output.write_text(json.dumps({'model':MODEL,'version':VERSION,
             'scope':'development only; selected fields, not complete semantics or application',
             'requested':args.limit,'processed':len(rows),
             'baseline_exact':sum(r['baseline_projection_exact'] for r in rows),
             'ai_exact':sum(r['ai_projection_exact'] for r in rows),'rows':rows},
             ensure_ascii=False,indent=2))
    if not any(r['candidate'] is not None for r in rows):
        raise SystemExit('No validated inference response')
if __name__=='__main__':
    main()
