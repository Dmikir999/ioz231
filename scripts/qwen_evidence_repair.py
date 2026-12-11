"""Conservative postprocessing of a Qwen candidate, not an application gate.
Only deterministic corrections justified by explicit text structure. No gold
labels, no second model. Unmatched text is unchanged. Record every correction.
"""
import copy,re
from scripts.vk_language import pair_numbers,date_values,normalize
from scripts.qwen_semantic_v2 import dates,norm,group

def repair(post,answer):
    result=copy.deepcopy(answer)
    changes=[]
    if result.get('статус')!='изменение' or not isinstance(result.get('операции'),list):
        return result,changes
    text=normalize(post['text'])
    # Single transfer with explicit "переносится с ... на ..." only.
    # Require exactly two dates in the matching clause, no other dates or
    # transfer verbs, and same old/new date values as in the candidate.
    # Don't remove a pair if the source clause actually contains a pair.
    ops=result['операции']
    if len(ops)==1 and ops[0].get('тип')=='перенос':
        op=ops[0]
        m=re.search(r'\bперен(?:ос(?:ится|ятся)|ес[её]н[аоы]?)\s+с\s+(.+?)\s+на\s+(.+)$',text,re.I|re.S)
        if m and not re.search(r'\b(?:вместо|соответственно|подгрупп\w*|п/г)\b',m[2],re.I):
            try:
                src=date_values(m[1],post['date']); dst=date_values(m[2],post['date'])
                source_pairs=pair_numbers(m[1]); dest_pairs=pair_numbers(m[2])
                old=[dates(x,post['date']) for x in op.get('старые даты',[])]
                new=[dates(x,post['date']) for x in op.get('новые даты',[])]
                if (len(src)==len(dst)==1 and src!=dst
                    and set(date_values(text,post['date']))==set(src+dst)
                    and old==src and new==dst and not source_pairs and dest_pairs
                    and sorted(op.get('старые пары',[]))==sorted(dest_pairs)
                    and sorted(op.get('новые пары',[]))==sorted(dest_pairs)
                    and not re.search(r'\bпар\w*|\b(?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\b',m[1],re.I)):
                    op['старые пары']=[]
                    changes.append('removed copied destination pairs: explicit source clause has no pair')
            except (TypeError,KeyError,ValueError):pass
    return result,changes
