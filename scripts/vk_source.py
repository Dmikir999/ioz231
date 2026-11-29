"""VK transport and reversible cache reconciliation. Network failures never imply deletion."""
import json
import os
from datetime import datetime, timedelta, date
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from scripts.domain import GROUP, TZ, _target
from scripts.vk_language import date_values

OWNER=-70091881


def request(method, params):
    token=os.getenv('VK_TOKEN','').strip()
    if not token:
        raise RuntimeError('Не задан VK_TOKEN')
    body=urlencode({**params,'access_token':token,'v':'5.199'}).encode()
    req=Request('https://api.vk.com/method/'+method, data=body,
                headers={'User-Agent':'IOZ231Schedule/3.0','Accept':'application/json'})
    try:
        with urlopen(req,timeout=28) as response:
            blob=response.read(4_000_001)
            if len(blob)>4_000_000:raise ValueError('Ответ VK слишком большой')
            doc=json.loads(blob)
    except (OSError, ValueError) as exc:
        raise RuntimeError('Ошибка получения VK: '+type(exc).__name__) from None
    if not isinstance(doc,dict) or 'error' in doc or 'response' not in doc:
        raise RuntimeError('VK не подтвердил запрос')
    return doc['response']


def checked_items(value):
    items=value.get('items') if isinstance(value,dict) else value
    if not isinstance(items,list):
        raise ValueError('Некорректный список публикаций VK')
    for item in items:
        if not isinstance(item,dict) or type(item.get('id')) is not int or item.get('owner_id')!=OWNER:
            raise ValueError('Некорректный источник публикации VK')
        if not item.get('is_deleted') and (not isinstance(item.get('text'),str) or type(item.get('date')) is not int or item['date']<=0):
            raise ValueError('Некорректная публикация VK')
        if not isinstance(item.get('attachments',[]),list):
            raise ValueError('Некорректные вложения VK')
    return items


def fetch_vk_posts(periods=None):
    """Scan the semester window, refusing incomplete or unstable pagination."""
    if not periods:
        result=request('wall.get',{'owner_id':OWNER,'count':100})
        if not isinstance(result,dict) or type(result.get('count')) is not int:
            raise ValueError('Некорректный ответ стены VK')
        return checked_items(result)
    cutoff=periods[0][0]-timedelta(days=30)
    rows={}
    offset=0
    total=None
    for _ in range(100):
        result=request('wall.get',{'owner_id':OWNER,'count':100,'offset':offset})
        if not isinstance(result,dict) or type(result.get('count')) is not int or result['count']<0:
            raise ValueError('Некорректный ответ стены VK')
        if total is None:total=result['count']
        elif total!=result['count']:raise ValueError('Стена VK изменилась во время загрузки')
        page=checked_items(result)
        if not page:
            if offset>=total:return list(rows.values())
            raise ValueError('Неполная страница VK')
        older=False
        for post in page:
            if post['id'] in rows:raise ValueError('Повтор публикации при загрузке VK')
            rows[post['id']]=post
            if not post.get('is_pinned') and not post.get('is_deleted'):
                older=datetime.fromtimestamp(post['date'],TZ).date()<cutoff
        offset+=len(page)
        if offset>=total or older:return list(rows.values())
    raise ValueError('Превышен предел полной синхронизации VK')


def fetch_known_posts(ids):
    rows=[]
    for offset in range(0,len(ids),50):
        batch=ids[offset:offset+50]
        result=checked_items(request('wall.getById',{'posts':','.join(f'{OWNER}_{i}' for i in batch)}))
        if any(p['id'] not in batch for p in result):
            raise ValueError('Неожиданная публикация VK')
        rows.extend(result)
    return rows


def in_semester(post, periods):
    try:
        stamp=datetime.fromtimestamp(post['date'],TZ).date()
        try:
            mentioned=[date.fromisoformat(d) for d in date_values(post.get('text',''),post['date'])]
        except ValueError:
            mentioned=[]
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return False
    return any(a<=d<=b for a,b in periods for d in mentioned) or periods[0][0]-timedelta(days=30)<=stamp<=periods[-1][1]


def active_posts(history, periods):
    return [p for p in history if isinstance(p,dict) and p.get('owner_id')==OWNER
            and (p.get('state','active')=='active' or p.get('state')=='unavailable' and p.get('retain_applied') is True) and _target(p.get('text','')) and in_semester(p,periods)]


def snapshot(post):
    return {'id':post['id'],'owner_id':OWNER,'date':post['date'],'edited':post.get('edited',0),
            'text':post['text'],'attachments':[{'type':a.get('type','')} for a in post.get('attachments',[]) if isinstance(a,dict)]}


def post_url(post):
    return f"https://vk.com/wall{OWNER}_{post['id']}"


def retained_links(history, periods):
    return {post_url(p) for p in active_posts(history, periods)
            if p.get('state')=='unavailable' and p.get('retain_applied') is True}


def sync_history(previous, recent, lookup, periods, *, applied_links=()):
    applied_links=set(applied_links)
    known={p['id']:dict(p) for p in previous if isinstance(p,dict) and type(p.get('id')) is int and p.get('owner_id')==OWNER}
    visible={p['id']:p for p in checked_items(recent)}
    missing=sorted(i for i,p in known.items() if i not in visible and in_semester(p,periods))
    if missing:
        found=checked_items(lookup(missing))
        if any(p['id'] not in missing for p in found):
            raise ValueError('Неожиданная публикация VK')
        visible.update((p['id'],p) for p in found)
    for ident in set(visible)|set(missing):
        post=visible.get(ident)
        old=known.get(ident)
        if post is None or post.get('is_deleted'):
            if old:
                known[ident]={**old,'state':'unavailable',
                              'unavailable_reason':'deleted' if post is not None else 'missing',
                              'retain_applied':old.get('state','active') in ('active','unavailable')
                              and (post_url(old) in applied_links or old.get('retain_applied') is True)}
            continue
        candidate=snapshot(post)
        if old and (post_url(old) in applied_links or old.get('retain_applied') is True):
            confirmed=snapshot(old)
            if any(candidate[k]!=confirmed[k] for k in ('text','attachments','date')):
                known[ident]={**old,'state':'unavailable','retain_applied':True,
                              'unavailable_reason':'edited','pending_revision':candidate}
                continue
        if not _target(post['text']):
            if old:
                known[ident]={**snapshot(post),'state':'irrelevant'}
            continue
        known[ident]=snapshot(post)
    warnings=[]
    for p in known.values():
        if p.get('state')!='unavailable' or not in_semester(p,periods):
            continue
        cause={'deleted':'удалена','edited':'изменена; новая редакция ожидает проверки'}.get(p.get('unavailable_reason'),'не возвращается API')
        action=('Сохранено последнее подтверждённое изменение; требуется сверка.'
                if p.get('retain_applied') else 'Изменение не применяется; требуется сверка.')
        warnings.append(f'Публикация VK №{p["id"]}: {cause}. {action}')
    return sorted(known.values(),key=lambda p:p['id']),warnings
