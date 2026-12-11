"""Compare baseline and fact-index Qwen on identical development cases."""
import json
import time
import argparse
from collections import Counter
from pathlib import Path
from scripts.qwen_relations import candidate, baseline_projection, FIELDS, VERSION

def canonical(ops):
    return Counter(json.dumps({k:sorted(op[k]) if isinstance(op[k],list) else op[k]
                               for k in FIELDS},ensure_ascii=False,sort_keys=True)
                   for op in ops)

def score(case, generate=None):
    post=case['post']
    parsed,base=baseline_projection(post)
    expected=canonical(case['expected'])
    baseline=canonical(base)==expected and not parsed['unparsed']
    result=candidate(post,generate) if generate is not None else candidate(post)
    ai=result['candidate']
    ai_exact=bool(ai is not None and not ai['review'] and canonical(ai['operations'])==expected)
    selected=bool(parsed['requires_review'] and ai is not None and not ai['review'] and ai['operations'])
    hybrid=ai_exact if selected else baseline
    return dict(id=post['id'],description=case['description'],baseline_exact=baseline,
        ai_exact=ai_exact,selected_ai=selected,hybrid_exact=hybrid,
        improved=hybrid and not baseline,regressed=baseline and not hybrid,
        baseline=base,baseline_unparsed=parsed['unparsed'],expected=case['expected'],**result)

def summarize(rows):
    counts={k:sum(r[k] for r in rows) for k in ('baseline_exact','ai_exact','hybrid_exact','improved','regressed','selected_ai')}
    return dict(version=VERSION,scope='purposive development cases; limited semantic projection; no production writes',
                total=len(rows),net_gain=counts['improved']-counts['regressed'],**counts,rows=rows)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
    rows=[]
    for case in cases:
        start=time.monotonic()
        row=score(case)
        row['seconds']=round(time.monotonic()-start,2)
        rows.append(row)
        print('RELATION',row['id'],{k:row[k] for k in ('baseline_exact','ai_exact','hybrid_exact','improved','regressed','seconds')},row.get('error',''),flush=True)
        args.output.write_text(json.dumps(summarize(rows),ensure_ascii=False,indent=2),encoding='utf-8')
    print('SUMMARY',json.dumps({k:v for k,v in summarize(rows).items() if k!='rows'}),flush=True)
if __name__=='__main__': main()
