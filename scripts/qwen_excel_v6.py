"""Independent, conservative read-only Excel screening for V6 shadow output."""
from datetime import datetime
from scripts.group_context import GroupContext
from scripts.vk_reconcile import target_rows

def snapshot_for(post,group,snapshots):
    eligible=[]
    for s in snapshots:
        try:
            t=datetime.fromisoformat(s['imported_at'])
            if s['group']!=group or t.utcoffset() is None or t.timestamp()>post['date'] or s.get('warnings'):continue
            entries=s['entries']
            if not entries or any(e.get('source')!='base' or e.get('changed') or e.get('cancelled') or e.get('group')!=group for e in entries):continue
            if len({e['id'] for e in entries})!=len(entries):continue
            eligible.append((t.timestamp(),s))
        except (KeyError,ValueError,TypeError,AttributeError):continue
    if not eligible:return None
    latest=max(t for t,s in eligible)
    found=[s for t,s in eligible if t==latest]
    return found[0] if len(found)==1 else None

def screen(post,answer,snapshots):
    reports=[]
    for op in answer['операции']:
        row={'status':'review','source_row_ids':[],'destination_clear':None,'reason':'unsupported scope'}
        reports.append(row)
        if (op['тип'] not in ('отмена','аудитория','перенос') or len(op.get('группы',[]))!=1 or
            len(op.get('преподаватели',[]))!=1 or len(op.get('старые даты',[]))!=1 or op.get('подгруппы') or op.get('охват')):
            continue
        group=op['группы'][0]
        snap=snapshot_for(post,group,snapshots)
        if not snap:row['reason']='no unique pre-publication base snapshot';continue
        try:
            grid={int(k):tuple(v) for k,v in snap.get('pairs',{}).items()}
            ctx=GroupContext(group,grid)
            def slots(key):
                return [ctx.slots[n] for n in op.get(key,[])]
            wanted=slots('старые пары')
            typ={'отмена':'cancel','аудитория':'room','перенос':'transfer'}[op['тип']]
            kinds={'':'','лекция':'lecture','практика':'practice','экзамен':'exam'}
            probe={'type':typ,'teachers':op['преподаватели'],'teacher_evidence':[post['text']],
                   'text':post['text'],'kind':kinds[op.get('вид','')],
                   'subject_evidence':[op['предмет']] if op.get('предмет') else []}
            # Do not silently drop explicitly written initials when narrowing identity.
            from scripts.vk_language import TEACHER, normalize
            probe['teacher_evidence']=[m[0] for m in TEACHER.finditer(normalize(post['text']))]
            matches=target_rows(snap['entries'],probe,op['старые даты'][0],wanted,context=ctx)
            # A room-only notice can explicitly cover every dated lesson of one named teacher.
            # This proves existence only; multiple lessons never authorize a transfer.
            if not matches or (wanted and (len(matches)!=len(set(wanted)) or {m['time'] for m in matches}!=set(wanted))) or (not wanted and typ!='room' and len(matches)!=1):
                raise ValueError('source not unique per slot')
            ids={m['id'] for m in matches}
            if len(ids)!=len(matches):raise ValueError('duplicate source rows')
            row['source_row_ids']=sorted(ids)
            row['scope_count']=len(ids)
            if typ=='room' and len(op.get('аудитории',[]))!=1:raise ValueError('room not unique')
            if typ=='transfer':
                new=slots('новые пары'); days=op.get('новые даты',[])
                if len(days)!=1 or not new or len(new)!=len(matches):raise ValueError('destination mapping incomplete')
                row['destination_clear']=not any(e['date']==days[0] and e['time'] in new and e['id'] not in ids for e in snap['entries'])
                if not row['destination_clear']:raise ValueError('destination occupied')
            row['status']='source_exists'
            row['reason']='read-only screen; no authorization, no historical effect proof'
        except (KeyError,TypeError,ValueError,AttributeError) as e:row['reason']=str(e)
    return {'operations':reports,'accepted_for_application':False}
