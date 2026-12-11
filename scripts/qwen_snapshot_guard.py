"""Independent, read-only Excel identity screen for simplified Qwen output.

Presence of matching source rows is necessary, never sufficient for automatic
application. Compact output cannot express every source slot, so no change is
authorized by this module.
"""
from datetime import datetime
from scripts.group_context import GroupContext
from scripts.vk_reconcile import target_rows
from scripts.qwen_single import normalize_candidate

def screen(post,answer,snapshots):
    ops=normalize_candidate(post,answer)
    result=[]
    for op in ops:
        row={'type':op['тип'],'status':'review','source_row_ids':[],'may_apply':False}
        result.append(row)
        if op['тип'] not in ('отмена','аудитория'):
            row['reason']='compact schema cannot establish original transfer slots'
            continue
        if len(op['группы'])!=1 or len(op['преподаватели'])!=1:
            row['reason']='ambiguous identity or group'
            continue
        group=op['группы'][0]
        if op['пары']:
            row['reason']='verified historical pair grid required'
            continue
        eligible=[]
        for snap in snapshots:
            if snap.get('group')!=group:continue
            try:
                stamp=datetime.fromisoformat(snap['imported_at'])
                if stamp.tzinfo is not None and stamp.timestamp()<=post['date']:
                    eligible.append((stamp.timestamp(),snap))
            except (TypeError,KeyError,ValueError):continue
        if not eligible:
            row['reason']='no historical snapshot'
            continue
        latest=max(t for t,s in eligible)
        snapshots_at_time=[s for t,s in eligible if t==latest]
        if len(snapshots_at_time)!=1:
            row['reason']='ambiguous historical snapshot'
            continue
        snap=snapshots_at_time[0]
        try:
            ctx=GroupContext(group,{})
            typ='room' if op['тип']=='аудитория' else 'cancel'
            kind={'лекция':'lecture','практика':'practice','':''}[op['вид']]
            matches=target_rows(snap['entries'],{'type':typ,'teachers':op['преподаватели'],
                'text':post['text'],'teacher_evidence':[post['text']],'kind':kind},
                op['дата'],[],context=ctx)
            if not matches or len({m['id'] for m in matches})!=len(matches):
                raise ValueError('missing or duplicate source identity')
            row['source_row_ids']=[m['id'] for m in matches]
            row['status']='source_exists'
            row['reason']='source rows exist; relation, complete scope and application not certified'
        except (ValueError,TypeError,KeyError) as exc:
            row['reason']=str(exc)
    return {'status':'shadow_only','operations':result,'accepted_for_application':False}
