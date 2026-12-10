"""Read-only exact text extraction benchmark. Never writes schedule data."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from scripts.vk_language import parse_post

FIELDS=('type','groups','teachers','source_dates','destination_dates','source_pairs','destination_pairs','rooms','subgroup')

EXTRA_FIELDS = ('kind', 'source_times', 'destination_times', 'subject_evidence',
                'field', 'old_value', 'new_value', 'replacement_room', 'all_day')
LIST_FIELDS = frozenset(('groups','teachers','source_dates','destination_dates','source_pairs',
                         'destination_pairs','rooms','source_times','destination_times','subject_evidence'))


def canonical(op, fields=FIELDS):
    values = []
    for key in fields:
        value = op[key] if key in FIELDS else op.get(key, [] if key in LIST_FIELDS else False if key == 'all_day' else None)
        values.append(tuple(sorted(value)) if isinstance(value, list) else value)
    return tuple(values)


def evaluate(archive, labels):
    posts=archive['items']
    indexed={p['id']:p for p in posts}
    if len(indexed)!=len(posts):
        raise ValueError('Duplicate archive IDs')
    fields = tuple(labels.get('score_fields', FIELDS))
    if len(set(fields)) != len(fields) or not set(FIELDS) <= set(fields) <= set(FIELDS + EXTRA_FIELDS):
        raise ValueError('Invalid benchmark fields')
    cases=labels['cases']
    if len({c['id'] for c in cases})!=len(cases):
        raise ValueError('Duplicate label IDs')
    rows=[]
    for case in cases:
        p=indexed[case['id']]
        if hashlib.sha256(p['text'].encode()).hexdigest()!=case['text_sha256']:
            raise ValueError(f"Text revision differs for post {p['id']}")
        expected=case['expected']
        if expected is None:
            rows.append({'id':p['id'],'status':'unlabeled'})
            continue
        actual=parse_post(p)
        wanted=Counter(canonical(o, fields) for o in expected)
        got=Counter(canonical(o, fields) for o in actual['operations'])
        full=got==wanted and not actual['unparsed']
        rows.append({'id':p['id'],'status':'exact' if full else 'mismatch',
                     'expected_operations':len(expected),'actual_operations':len(actual['operations']),
                     'exact_operations':sum((wanted & got).values()),
                     'requires_review':actual['requires_review'],
                     **({'actual':[{k:o.get(k, [] if k in LIST_FIELDS else False if k == 'all_day' else None) for k in fields} for o in actual['operations']],
                         'unparsed':actual['unparsed']} if not full else {})})
    counts=Counter(r['status'] for r in rows)
    labeled=counts['exact']+counts['mismatch']
    return {'counts':dict(counts),'labeled_posts':labeled,'sample_posts':len(rows),
            'exact_labeled_rate':counts['exact']/labeled if labeled else None,
            'conservative_sample_rate':counts['exact']/len(rows) if rows else None,
            'review_among_exact':sum(r['requires_review'] for r in rows if r['status']=='exact'),
            'rows':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('labels',type=Path)
    args=parser.parse_args()
    raw=args.archive.read_bytes()
    labels=json.loads(args.labels.read_bytes())
    if hashlib.sha256(raw).hexdigest()!=labels['archive_sha256']:
        parser.error('Archive checksum differs')
    print(json.dumps(evaluate(json.loads(raw),labels),ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
