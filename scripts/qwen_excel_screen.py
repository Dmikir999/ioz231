"""Conservative read-only screen against an Excel-derived snapshot.

This is not a semantic validator or application path. A match cannot authorize
a change; it only proves a candidate source row exists in this snapshot.
"""
from scripts.vk_ai import validate
from scripts.vk_reconcile import target_rows
from scripts.group_context import GroupContext

def screen(post, candidate, snapshots):
    answer=validate(post,candidate)
    reports=[]
    for op in answer['operations']:
        row={'type':op['type'],'groups':op['groups'],'status':'review','matches':[]}
        reports.append(row)
        if (answer['review'] or op['type'] not in ('room','cancel','transfer')
            or len(op['groups'])!=1 or op['subgroup'] or op['all_day']
            or len(op['source_dates'])!=1 or len(op['teachers'])!=1
            or not op['source_pairs'] or op['source_times']):
            row['reason']='unsupported or insufficient explicit scope'
            continue
        group=op['groups'][0]
        snapshot=snapshots.get(group)
        if not snapshot or snapshot.get('group')!=group:
            row['reason']='missing group snapshot'
            continue
        try:
            context=GroupContext(group,{int(n):tuple(t) for n,t in snapshot.get('pairs',{}).items()})
            if any(n not in context.slots for n in op['source_pairs']):
                raise ValueError('unknown pair grid')
            times=[context.slots[n] for n in op['source_pairs']]
            # Preserve the original evidence for initial/name disambiguation.
            matches=target_rows(snapshot['entries'],{'type':op['type'],'teachers':op['teachers'],
                    'text':'\n'.join(op['evidence']),'teacher_evidence':op['evidence']},
                    op['source_dates'][0],times,context=context)
            if len(matches)!=len(set(times)) or {m['time'] for m in matches}!=set(times):
                raise ValueError('source row not unique per slot')
            if len({m['id'] for m in matches})!=len(matches):
                raise ValueError('duplicate lesson identity')
            row['matches']=[m['id'] for m in matches]
            row['status']='source_exists'
            row['reason']='snapshot only; semantic and historical checks still required'
        except (ValueError,KeyError,TypeError) as exc:
            row['reason']=str(exc)
    return {'status':'shadow_only','operations':reports}
