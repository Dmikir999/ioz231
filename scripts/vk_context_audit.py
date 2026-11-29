"""Measure real target-post acceptance without mutating published data."""
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from scripts import domain
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile

def evaluate(entries, posts, periods=None, *, previous_base=(), previous_schedule=(), historical_bases=()):
    rows=[]
    trial=entries
    unique={}
    for post in posts:
        key=(post.get('owner_id'),post.get('id'))
        if key not in unique or post.get('edited',0)>=unique[key].get('edited',0):
            unique[key]=post
    for post in sorted(unique.values(),key=lambda p:(p.get('date',0),p.get('id',0))):
        key=(post.get('owner_id'),post.get('id'))
        if not domain._target(post.get('text','')):
            continue
        parsed=parse_post(post)
        eligible=[(stamp,rows) for stamp,rows in historical_bases if stamp<=post['date']]
        prior=max(eligible,key=lambda x:x[0])[1] if eligible else previous_base
        candidate,report=reconcile(trial,post,periods,previous_base=prior,previous_schedule=previous_schedule)
        status=report['status']
        if status=='applicable':
            trial=candidate
        rows.append(dict(id=post['id'],status=status,parser_review=parsed['requires_review'],
                         historical_snapshot_at=max((stamp for stamp,_ in eligible),default=None),
                         historical_snapshot_count=len(eligible),
                         target_operations=[{k:o.get(k) for k in ('type','groups','teachers','source_dates','source_pairs','destination_dates','destination_pairs','flags')} for o in parsed['operations'] if domain.GROUP in o.get('groups',[])],
                         reasons=[report.get('reason')] if report.get('reason') else
                         [o.get('reason') for o in report['operations'] if o['status']=='review']))
    counts=Counter(r['status'] for r in rows)
    total=len(rows)
    return dict(total=total,counts=dict(counts),automatic_rate=counts['applicable']/total if total else None,
                review_reasons=dict(Counter(reason for r in rows for reason in r['reasons'] if reason)),rows=rows)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('entries',type=Path)
    p.add_argument('posts',type=Path)
    p.add_argument('--history',type=Path,nargs='*',default=[])
    args=p.parse_args()
    entries=json.loads(args.entries.read_text())
    posts=json.loads(args.posts.read_text())
    periods=None
    if isinstance(entries,dict):
        periods=[tuple(map(date.fromisoformat,p)) for p in entries.get('semester',{}).get('periods',[])]
        entries=entries['entries']
    if isinstance(posts,dict): posts=posts.get('items',posts.get('posts'))
    history=[]
    for path in args.history:
        snapshot=json.loads(path.read_text())
        stamp=datetime.fromisoformat(snapshot['imported_at'])
        if stamp.tzinfo is None:
            raise ValueError('Historical snapshot has no timezone')
        history.append((stamp.timestamp(),snapshot['entries']))
    print(json.dumps(evaluate(entries,posts,periods,historical_bases=history),ensure_ascii=False,indent=2))
