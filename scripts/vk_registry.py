"""Diagnostic registry; never authorizes or modifies lesson changes."""
from scripts.group_context import DEFAULT_CONTEXT
from scripts.domain import GROUP
from scripts.vk_source import REVIEW_REASONS, in_semester, post_url


def build_registry(history, periods, applied, notices, events, outcomes, *, context=DEFAULT_CONTEXT):
    applied=set(applied)
    reviews={n['url']:n for n in notices}
    lessons={}
    for event in events:
        lessons.setdefault(event['url'],set()).add(event['lesson_id'])
    rows=[]
    for post in sorted(history,key=lambda p:p['id']):
        if not in_semester(post,periods):
            continue
        url=post_url(post)
        state=post.get('state','active')
        outcome=outcomes.get(url,'unclassified')
        rejected_revision=state=='unavailable' and post.get('unavailable_reason')=='unverified_revision'
        if rejected_revision:
            outcome='review'
        elif url in applied:
            outcome='applied'
        elif url in reviews and outcome!='error':
            outcome='review'
        elif state in REVIEW_REASONS:
            outcome='review'
        elif state=='irrelevant':
            outcome='irrelevant'
        elif state=='unavailable':
            outcome='unavailable'
        rows.append({
            'post_id':post['id'],'url':url,'published_at':post['date'],
            'edited_at':max(post.get('edited',0) or 0,post.get('pending_edited',0) or 0),'source_state':state,
            'status':outcome,'lesson_ids':sorted(lessons.get(url,())),
            'reason':('Новая версия не подтверждена; сохранено последнее проверенное изменение'
                      if rejected_revision else reviews.get(url,{}).get('reason')
                      or post.get('unavailable_reason','') or REVIEW_REASONS.get(state,'').replace(GROUP, context.group)),
            'retained':post.get('retain_applied') is True,
        })
    return rows
