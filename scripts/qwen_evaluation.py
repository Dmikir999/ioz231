"""Read-only selection, independent labeling and exact evaluation of Qwen candidates."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from scripts.vk_ai import FIELDS, route, shadow, validate
from scripts.vk_language import parse_post

DEFAULT_INPUTS = ('data/posts.json','data/groups/ioz232/posts.json','data/groups/iyaz231/posts.json')
DEVELOPMENT = ('tests/vk_fresh_holdout.json','tests/vk_holdout_twenty.json')
SEMANTIC_FIELDS = tuple(k for k in FIELDS if k!='evidence')+('type','subgroup','all_day')

def read_posts(path):
    value=json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(value,dict):
        value=value.get('items',value.get('posts'))
    if not isinstance(value,list):
        raise ValueError('Expected list of posts')
    return value

def identity(p):
    if type(p.get('owner_id')) is not int or type(p.get('id')) is not int:
        raise ValueError('Invalid source identity')
    return (p['owner_id'],p['id'])

def digest(p):
    data={k:p.get(k) for k in ('owner_id','id','date','edited','text','attachments',
           'copy_history','is_deleted','text_truncated','academic_text_available','state')}
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,
                                     separators=(',',':')).encode()).hexdigest()

def select(posts, excluded=(), limit=500):
    """Newest chronological sample; all revisions of each development ID excluded."""
    excluded=set(excluded)
    latest={}
    for p in posts:
        key=identity(p)
        if key in excluded: continue
        stamp=max(p.get('date',0),p.get('edited',0) or 0)
        old=latest.get(key)
        if old is None or stamp>old[0]:
            latest[key]=(stamp,p)
        elif stamp==old[0] and digest(p)!=digest(old[1]):
            raise ValueError('Conflicting same-revision source: '+str(key))
    rows=sorted(latest.values(),key=lambda x:(x[0],identity(x[1])),reverse=True)
    return [p for _,p in rows[:limit]]

def manifest(posts):
    return {'version':1,'label_policy':'independent source reading; no parser or Qwen output in labeling file',
            'cases':[{'owner_id':p['owner_id'],'id':p['id'],'sha256':digest(p),
                      'post':p,'label':None} for p in posts]}

def signature(ops):
    return Counter(json.dumps({k:op[k] for k in SEMANTIC_FIELDS},ensure_ascii=False,sort_keys=True)
                   for op in ops)

def assess(man, results):
    """Exact supported-schema score; not full production semantics. Unknown labels never count as correct."""
    cases=man['cases']
    by_key={(r['owner_id'],r['id']):r for r in results}
    if len(by_key)!=len(results): raise ValueError('Duplicate results')
    keys=[identity(c) for c in cases]
    if len(set(keys))!=len(keys): raise ValueError('Duplicate cases')
    if set(by_key)-set(keys): raise ValueError('Unknown result')
    rows=[]
    for c in cases:
        key=identity(c)
        if identity(c['post'])!=key or digest(c['post'])!=c['sha256']:
            raise ValueError('Changed source revision')
        label=c['label']
        result=by_key.get(key)
        if result is not None and result['sha256']!=c['sha256']:
            raise ValueError('Changed result revision')
        if label is None:
            status='unlabeled'
        elif label.get('classification')=='outside_schema':
            status='outside_schema'
        elif label.get('classification') in ('actionable','non_actionable'):
            expected=validate(c['post'],{'operations':label['operations'],'review':False})
            if bool(expected['operations'])!=(label['classification']=='actionable'):
                raise ValueError('Label classification conflicts with operations')
            candidate=result.get('candidate') if result else None
            try:
                valid=validate(c['post'],candidate)
                correct=not valid['review'] and signature(valid['operations'])==signature(expected['operations'])
            except (ValueError,TypeError,KeyError):
                correct=False
            status='exact' if correct else 'mismatch'
        else:
            raise ValueError('Invalid label classification')
        rows.append({'owner_id':key[0],'id':key[1],'status':status})
    counts=Counter(r['status'] for r in rows)
    return {'scope':'exact supported-schema; no certification of full semantic or Excel application accuracy',
            'total':len(rows),'counts':dict(counts),
            'conservative_rate':counts['exact']/len(rows) if rows else None,
            'labels_complete':not counts['unlabeled'],'rows':rows}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',nargs='+',default=DEFAULT_INPUTS)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--limit',type=int,default=500)
    args=parser.parse_args()
    if args.limit<1: parser.error('limit must be positive')
    posts=[p for path in args.input for p in read_posts(path)]
    excluded={identity(p) for path in DEVELOPMENT for p in read_posts(path)}
    sample=select(posts,excluded,args.limit)
    args.output.write_text(json.dumps(manifest(sample),ensure_ascii=False,indent=2),encoding='utf-8')
    counts=Counter(route(p,parse_post(p)) for p in sample)
    print(json.dumps({'input_records':len(posts),'development_ids_excluded':len(excluded),
          'selected_unlabeled':len(sample),'routes':dict(counts),'requested':args.limit},
          ensure_ascii=False))
if __name__=='__main__': main()
