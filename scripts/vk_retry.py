"""Persist pending text bulletins, without authorizing any timetable writes."""
from hashlib import sha256
import json

from scripts.domain import ANY_GROUP_RE, _target, clean_vk_text
from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_source import OWNER, has_external_content, post_url


def fingerprint(value):
    encoded=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    return sha256(encoded.encode()).hexdigest()


def post_revision(post):
    return fingerprint([post['id'],post.get('edited',0),post.get('text','')])


def retry_queue(previous, active, notices, entries, now, *, verified, registry=(), prior_posts=(), neighbor=(), context=DEFAULT_CONTEXT):
    """Track evidence revisions; repeated identical checks do not churn the snapshot.

    Healthy replays retry the entire active text history in original order.
    Unhealthy runs keep queue records without trying to apply new evidence.
    """
    prior={row['post_id']:row for row in (previous if isinstance(previous,list) else []) if isinstance(row,dict)
           and type(row.get('post_id')) is int}
    jobs={p['id']:p for p in active if p.get('owner_id')==OWNER
          and type(p.get('id')) is int and p.get('state','active')=='active'
          and context.mentions(p.get('text','')) and not has_external_content(p)}
    deferred={p['id']:p for p in active if p.get('owner_id')==OWNER
              and type(p.get('id')) is int and p.get('state')=='unavailable'
              and (p.get('unavailable_reason')=='unverified_revision' and p.get('pending_edited')
                   or p.get('unavailable_reason')=='missing' and p['id'] in prior)}
    if verified:
        waiting={n['post_id']:n['reason'] for n in notices if n.get('post_id') in jobs}
    else:
        known={p['id']:post_revision(p) for p in prior_posts
               if p.get('owner_id')==OWNER and type(p.get('id')) is int}
        resolved={row['post_id'] for row in registry
                  if row.get('status') in ('applied','confirmed','irrelevant')}
        waiting={pid:'Ожидается одновременная проверка Excel и ВК'
                 for pid,p in jobs.items() if pid in prior or pid not in resolved
                 or known.get(pid)!=post_revision(p)}
    # Stable unless lesson evidence, text revision, or the queue outcome changes.
    excel=fingerprint(entries) if verified and waiting else None
    shared_excel = None
    stamp=now.isoformat()
    result=[]
    for pid,reason in sorted(waiting.items()):
        p=jobs[pid]
        before=prior.get(pid,{})
        revision=post_revision(p)
        evidence_revision = excel
        if verified and neighbor and {'231', '232'}.issubset(ANY_GROUP_RE.findall(clean_vk_text(p.get('text', '')))):
            if shared_excel is None:
                shared_excel = fingerprint([excel, neighbor])
            evidence_revision = shared_excel
        examined=before.get('last_examined')
        if not isinstance(examined,dict):
            examined={}
        if verified and (examined.get('post_revision')!=revision or examined.get('excel_revision')!=evidence_revision
                         or before.get('status')=='waiting_sources'):
            examined={'post_revision':revision,'excel_revision':evidence_revision,'at':stamp}
        result.append({'post_id':pid,'url':post_url(p),'edited_at':p.get('edited',0),
                       'post_revision':revision,'status':'review' if verified else 'waiting_sources',
                       'reason':reason,'first_seen_at':before.get('first_seen_at') or stamp,
                       'last_examined':examined or None})
    for pid,p in deferred.items():
        before=prior.get(pid,{})
        revision=p.get('pending_edited') or p.get('edited',0)
        result.append({'post_id':pid,'url':post_url(p),'edited_at':revision,
                       'post_revision':None,'status':'waiting_sources',
                       'reason':'Новая версия публикации ещё не подтверждена' if p.get('pending_edited')
                           else 'Публикация временно не вернулась из ВК',
                       'first_seen_at':before.get('first_seen_at') or stamp,
                       'last_examined':before.get('last_examined')})
    if not verified:
        # Keep previous evidence until a complete check can classify retirement.
        result.extend(dict(row,status='waiting_sources',reason='Ожидается одновременная проверка Excel и ВК')
                      for pid,row in prior.items() if pid not in jobs and pid not in deferred)
    return sorted(result,key=lambda row:row['post_id'])
