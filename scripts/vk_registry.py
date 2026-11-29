"""Diagnostic registry; never authorizes or modifies lesson changes."""
from scripts.vk_source import in_semester, post_url


def build_registry(history, periods, applied, notices, events, outcomes):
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
        if url in applied:
            outcome='applied'
        elif url in reviews and outcome!='error':
            outcome='review'
        elif state=='attachment_review':
            outcome='review'
        elif state=='irrelevant':
            outcome='irrelevant'
        elif state=='unavailable':
            outcome='unavailable'
        rows.append({
            'post_id':post['id'],'url':url,'published_at':post['date'],
            'edited_at':post.get('edited',0),'source_state':state,
            'status':outcome,'lesson_ids':sorted(lessons.get(url,())),
            'reason':reviews.get(url,{}).get('reason') or post.get('unavailable_reason','') or ('Вложение без подтверждённой группы' if state=='attachment_review' else ''),
            'retained':post.get('retain_applied') is True,
        })
    return rows
