"""Paired development benchmark. Does not publish or apply changes."""
import argparse,json,time
from pathlib import Path
from scripts.qwen_semantic_v2 import score,canonical
from scripts.qwen_semantic_v3 import infer
from scripts.vk_language import parse_post

# Projection is deliberately conservative; unsupported operation types fail.
def baseline(post):
    result=parse_post(post)
    types={'cancel':'отмена','transfer':'перенос','room':'аудитория','scheduled':'назначение','pending':'ожидание переноса','room_from':'периодическая аудитория'}
    ops=[]
    for o in result['operations']:
        t=o['type']
        if t in ('notice','reference','denial'):continue
        if t not in types:raise ValueError('unsupported baseline '+t)
        x={'тип':types[t],'группы':o.get('groups',[]),'преподаватели':o.get('teachers',[]),
           'старые даты':o.get('source_dates') or ([o['source_date']] if o.get('source_date') else []),
           'новые даты':o.get('destination_dates') or ([o['destination_date']] if o.get('destination_date') else []),
           'старые пары':o.get('source_pairs',[]),'новые пары':o.get('destination_pairs',[]),
           'аудитории':o.get('rooms',[])}
        if o.get('subgroup'):
            import re
            x['подгруппы']=re.findall(r'\d+',o['subgroup'])
        if o.get('kind'):x['вид']={'lecture':'лекция','practice':'практика'}.get(o['kind'],o['kind'])
        if o.get('subject_evidence'):x['предмет']=' '.join(o['subject_evidence'])
        # Baseline is not reinterpreted from gold labels.
        ops.append(x)
    return {'статус':'изменение' if ops else 'неуточненное изменение' if result['unparsed'] or result.get('requires_review') else 'нет замены','операции':ops}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=5);a=p.parse_args()
    cases=json.loads(Path('tests/fixtures/qwen_dev50_2024.json').read_text())['cases']
    examples=json.loads(Path('tests/fixtures/qwen_library_v3.json').read_text())['examples']
    assert len(cases)==50 and not ({c['id'] for c in cases}&{e['id'] for e in examples})
    rows=[]
    for c in cases[a.shard::a.shards]:
        row={'id':c['id'],'status':c['expected']['статус'],'exact':False,'baseline_exact':False,'unsupported':bool(c.get('unsupported'))}
        try:
            b=baseline(c);row['baseline']=b
            row['baseline_exact']=not row['unsupported'] and score(c,c['expected'],{'finish_reason':'stop','reply':json.dumps(b,ensure_ascii=False)})
        except Exception as e:row['baseline_error']=str(e)
        start=time.monotonic()
        try:
            row.update(infer(c,examples))
            row['exact']=not row['unsupported'] and score(c,c['expected'],row)
            row['predicted_status']=json.loads(row['reply'])['статус']
            row['repaired_exact']=not row['unsupported'] and score(c,c['expected'],dict(row,reply=row.get('repaired_reply',row['reply'])))
        except Exception as e:row['error']=type(e).__name__+': '+str(e)[:300]
        row['seconds']=round(time.monotonic()-start,2)
        rows.append(row)
        a.output.write_text(json.dumps({'mode':'v3','shard':a.shard,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
        print('DEV50',json.dumps(row,ensure_ascii=False),flush=True)
    print('DEV50_SUMMARY','v3',a.shard,sum(x['exact'] for x in rows),len(rows),'repaired',sum(x.get('repaired_exact',False) for x in rows),'baseline',sum(x['baseline_exact'] for x in rows),flush=True)
if __name__=='__main__':main()
