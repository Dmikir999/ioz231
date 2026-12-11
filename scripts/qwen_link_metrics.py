"""Per-field association metrics, not just unordered fact recall."""
from collections import Counter
import json
from scripts.qwen_semantic_v2 import canonical
FIELDS={'group':['группы'],'teacher':['преподаватели'],'date':['старые даты','новые даты'],'pair':['старые пары','новые пары'],'room':['аудитории'],'subgroup':['подгруппы']}
def links(post,answer,expected):
    names={x for o in expected['операции'] for x in o.get('преподаватели',[])}
    try:_,ops=canonical(answer,post,names)
    except (ValueError,TypeError,KeyError,AttributeError):return {k:Counter() for k in FIELDS}
    result={k:Counter() for k in FIELDS}
    for raw,count in ops.items():
        o=json.loads(raw)
        for k,fields in FIELDS.items():
            # Link each role/value to every other explicit field within the
            # same operation. Strict metric: a wrong association fails even
            # when the global set of facts is unchanged.
            anchor=json.dumps({a:b for a,b in o.items() if a not in fields},sort_keys=True,ensure_ascii=False)
            for field in fields:
                for value in o[field]:result[k][(field,str(value),anchor)]+=count
    return result
def field_counts(case,reply):
    e=case['expected']
    if case.get('unsupported'):return {}
    try:a=json.loads(reply)
    except (ValueError,TypeError):a={'статус':'нет замены','операции':[]}
    x,y=links(case,a,e),links(case,e,e)
    return {k:{'tp':sum((x[k]&y[k]).values()),'pred':sum(x[k].values()),'gold':sum(y[k].values())} for k in FIELDS}
