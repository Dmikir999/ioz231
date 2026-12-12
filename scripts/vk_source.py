"""VK transport and reversible cache reconciliation. Network failures never imply deletion."""
import json
import os
import re
import time
from datetime import datetime, timedelta, date
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from scripts.domain import GROUP, TZ, _target
from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_language import date_values, parse_post

OWNER=-70091881


def _request_once(method, params):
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


def request(method, params):
    for attempt in range(3):
        try:
            return _request_once(method, params)
        except RuntimeError as exc:
            if attempt == 2 or str(exc) == 'Не задан VK_TOKEN':
                raise
            time.sleep(2 ** attempt)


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



def wall_head_evidence(items):
    """Compare only data that can change timetable history, not view counters."""
    return [
        (p['id'],bool(p.get('is_deleted')),bool(p.get('is_pinned')),
         None if p.get('is_deleted') else snapshot(p))
        for p in items
    ]


class WallChanged(RuntimeError):
    """The paginated wall changed while reading; no partial history is usable."""


def fetch_vk_posts(*, since=None, max_pages=100):
    """Read overlapping pages up to a time boundary; fail closed on gaps."""
    def page(offset):
        params={'owner_id':OWNER,'count':100}
        if offset:
            params['offset']=offset
        result=request('wall.get',params)
        if not isinstance(result,dict) or type(result.get('count')) is not int or result['count']<0:
            raise ValueError('Некорректный ответ стены VK')
        items=checked_items(result)
        if len(items)>100 or len({p['id'] for p in items})!=len(items):
            raise ValueError('Некорректная страница VK')
        return result['count'],items

    total,first=page(0)
    if since is None:
        return first
    rows={}
    previous=None
    offset=0
    for _ in range(max_pages):
        count,items=(total,first) if offset==0 else page(offset)
        if count!=total or len(items)!=min(100,max(0,total-offset)):
            raise WallChanged('История VK изменилась или неполна')
        if previous is not None and wall_head_evidence(previous[-10:]) != wall_head_evidence(items[:10]):
            raise WallChanged('Разрыв страниц VK')
        rows.update((p['id'],p) for p in items)
        dated=[p['date'] for p in items if not p.get('is_deleted') and not p.get('is_pinned')]
        if offset+len(items)>=total or (dated and max(dated)<since):
            check_count, check_first = page(0)
            if check_count != total or wall_head_evidence(check_first) != wall_head_evidence(first):
                raise WallChanged('Стена VK изменилась во время проверки')
            return list(rows.values())
        previous=items
        offset+=90
    raise RuntimeError('Превышен предел восстановления истории VK')


def fetch_vk_history(*,since,max_pages=100):
    """Retry a moving wall from page one, without combining partial attempts."""
    for attempt in range(3):
        try:
            return fetch_vk_posts(since=since,max_pages=max_pages)
        except WallChanged:
            if attempt==2:
                raise
            time.sleep(2**attempt)



def fetch_known_posts(ids):
    rows=[]
    for offset in range(0,len(ids),50):
        batch=ids[offset:offset+50]
        result=checked_items(request('wall.getById',{'posts':','.join(f'{OWNER}_{i}' for i in batch)}))
        if len({p['id'] for p in result})!=len(result) or any(p['id'] not in batch for p in result):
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


def active_posts(history, periods, *, context=DEFAULT_CONTEXT):
    return [p for p in history if isinstance(p,dict) and p.get('owner_id')==OWNER
            and (p.get('state','active')=='active' or p.get('state')=='unavailable' and p.get('retain_applied') is True) and context.mentions(p.get('text','')) and in_semester(p,periods)]


def has_external_content(post):
    return bool(post.get('attachments') or post.get('copy_history'))


# These announcements might affect the group, but the statement alone
# cannot prove it. Keep them out of active_posts and the lesson resolver.
GENERAL_SCOPE = re.compile(
    r'\b(?:все(?:х|м|ми)?\s+(?:групп\w*|курс\w*|студент\w*|поток\w*|заняти\w*|пар\w*)'
    r'|весь\s+(?:поток|курс)|(?:курс\s+)?(?:[1-6](?:[-– ]?(?:й|го|му|м))?|I{1,3}|IV|VI?)\s*курс\w*'
    r'|(?:для\s+)?всего\s+потока)\b', re.I)
TIMETABLE_CHANGE = re.compile(
    r'\b(?:отмен\w*|перен[её]с\w*|перенос\w*|вместо|замен\w*'
    r'|не\s+состо\w*|(?:измен\w*|смен\w*)\s+(?:в\s+)?(?:расписани\w*|аудитори\w*)'
    r'|расписани\w*\s+(?:скорректирован\w*|внесен[оы]\s+(?:изменени\w*|корректировк\w*)))\b', re.I)
TIMETABLE_WORD = re.compile(
    r'\b(?:заняти\w*|пар(?:а|ы|у|е|ой|ам|ах)?|лекци\w*|практ\w*|семинар\w*|аудитори\w*|расписани\w*)\b',
    re.I)
EXPLICIT_GROUP = re.compile(
    r'(?:#[А-ЯЁA-Z]{2,}[\s_–—-]*|(?<![А-ЯЁA-Z0-9])[А-ЯЁA-Z]{2,}[-_–—]\s*'
    r'|\b(?:ИОЗ|ИЯЗ|ИСТ|ИСТОБЩ)\s+)[0-9]{3}(?![0-9])', re.I)


# The group belongs to the admission cohort ИОЗ-23. Cohort-only labels
# are candidates for review, never a proof that a particular lesson changed.
TARGET_COHORT = GROUP[:-1]
COHORT_TOKEN = re.compile(r'(?<![А-ЯЁA-Z0-9])ИОЗ[ _‐‑–—−-]*23(?![А-ЯЁA-Z0-9.]|[-–—]\d)', re.I)


# Explicit recruitment notices with decorative photos are not timetable
# bulletins. Keep documents, forwards, empty captions and mixed subjects
# on review; never use this filter to discard an earlier accepted change.
RECRUITMENT_HEADER = re.compile(
    r'^[\s❗‼️⚠️]*(?:(?:СРОЧНАЯ\s+)?ВАКАНСИ[ЯИ]\s+ДЛЯ\s+(?:СТУДЕНТОВ|ВЫПУСКНИКОВ)'
    r'|ИНФОРМАЦИЯ\s+О\s+ТРУДОУСТРОЙСТВЕ\s+ДЛЯ\s+(?:СТУДЕНТОВ|ОБУЧАЮЩИХСЯ))\b', re.I)
POSSIBLE_LESSON_CONTENT = re.compile(
    r'расписани|заняти|лекци|семинар|аудитори|отмен|перенос|перен[её]с|замен|вместо|не\s+буд[еу]т'
    r'|(?<!\w)пар(?:а|ы|у|е|ой|ам|ах)(?!\w)|(?:\bауд\.\s*\d)', re.I)


def clearly_unrelated_photo(post):
    text = post.get('text') or ''
    attachments = post.get('attachments') or []
    return bool(
        not post.get('copy_history') and attachments
        and all(isinstance(item, dict) and item.get('type') == 'photo' for item in attachments)
        and RECRUITMENT_HEADER.match(text)
        and not POSSIBLE_LESSON_CONTENT.search(text)
        and not TIMETABLE_CHANGE.search(text)
        and not EXPLICIT_GROUP.search(text)
    )


def uncertain_scope(post, periods, *, context=DEFAULT_CONTEXT):
    text = ' '.join(post.get('text','').split())
    if not in_semester(post, periods):
        return False
    if (COHORT_TOKEN.search(text) if context.group == GROUP else re.search(r'(?<!\w)'+re.escape(context.group[:-1])+r'(?!\w)',text,re.I)):
        parsed = parse_post(post)
        relevant = {'room', 'room_from', 'cancel', 'transfer', 'scheduled', 'restriction',
                    'field_replacement', 'teacher_replacement', 'subject_replacement', 'notice'}
        if any(context.group[:-1] in op['groups'] and op['type'] in relevant for op in parsed['operations']):
            return True
        if TIMETABLE_CHANGE.search(text) and any(context.group[:-1] in item.get('groups', ()) for item in parsed['unparsed']):
            return True
    return bool(GENERAL_SCOPE.search(text) and TIMETABLE_CHANGE.search(text)
                and TIMETABLE_WORD.search(text) and not EXPLICIT_GROUP.search(text))


REVIEW_REASONS = {
    'attachment_review': 'Вложение или репост без подтверждённой группы',
    'scope_review': 'Общее изменение без номера группы; принадлежность ИОЗ-231 не подтверждена',
}


def snapshot(post):
    return {'id':post['id'],'owner_id':OWNER,'date':post['date'],'edited':post.get('edited',0),
            'text':post['text'],'attachments':[{'type':a.get('type','unknown') if isinstance(a,dict) else 'unknown'} for a in post.get('attachments',[])],
            **({'copy_history':True} if post.get('copy_history') else {})}


def post_url(post):
    return f"https://vk.com/wall{OWNER}_{post['id']}"


def retained_links(history, periods, *, context=DEFAULT_CONTEXT):
    return {post_url(p) for p in active_posts(history, periods, context=context)
            if p.get('state')=='unavailable' and p.get('retain_applied') is True}


def sync_history(previous, recent, lookup, periods, *, applied_links=(), context=DEFAULT_CONTEXT):
    applied_links=set(applied_links)
    known={p['id']:dict(p) for p in previous if isinstance(p,dict) and type(p.get('id')) is int and p.get('owner_id')==OWNER}
    recent=checked_items(recent)
    if len({p['id'] for p in recent})!=len(recent):
        raise ValueError('Повторяющиеся публикации VK')
    visible={p['id']:p for p in recent}
    missing=sorted(i for i,p in known.items() if i not in visible and in_semester(p,periods))
    if missing:
        found=checked_items(lookup(missing))
        if len({p['id'] for p in found})!=len(found) or any(p['id'] not in missing for p in found):
            raise ValueError('Неожиданная публикация VK')
        visible.update((p['id'],p) for p in found)
    stale_warnings=[]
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
        if old and (post.get('edited') or 0) < max(old.get('edited') or 0,old.get('pending_edited') or 0):
            stale_warnings.append(f'Публикация VK №{ident}: старая версия проигнорирована; сохранена последняя известная правка.')
            continue
        if not context.mentions(post['text']):
            # Reclassify only fresh or already unresolved recruitment notices.
            # A changed previously relevant post still follows the normal guards.
            if (clearly_unrelated_photo(post)
                    and (not old or old.get('state') in ('attachment_review', 'irrelevant'))
                    and post_url(post) not in applied_links
                    and not (old and old.get('retain_applied'))):
                if old:
                    known[ident] = {**snapshot(post), 'state': 'irrelevant'}
                continue
            review_state = ('attachment_review' if has_external_content(post) and in_semester(post,periods)
                            else 'scope_review' if uncertain_scope(post, periods, context=context) else None)
            if review_state:
                if old and (post_url(old) in applied_links or old.get('retain_applied') is True):
                    known[ident]={**old,'state':'unavailable','unavailable_reason':review_state,'retain_applied':True}
                else:
                    known[ident]={**snapshot(post),'state':review_state}
                continue
            if old:
                known[ident]={**snapshot(post),'state':'irrelevant'}
            continue
        known[ident]=snapshot(post)
    warnings=sorted(stale_warnings)
    for p in known.values():
        if p.get('state') in REVIEW_REASONS and in_semester(p,periods):
            warnings.append(f'Публикация VK №{p["id"]}: {REVIEW_REASONS[p["state"]].replace(GROUP, context.group)}; требуется сверка.')
        if p.get('state')!='unavailable' or not in_semester(p,periods):
            continue
        cause={'deleted':'удалена','attachment_review':'изменена на вложение без подтверждённой группы','scope_review':'изменена на общее объявление без номера группы',
               'unverified_revision':'новая версия не подтверждена'}.get(p.get('unavailable_reason'),'не возвращается API')
        action=('Сохранено последнее подтверждённое изменение; требуется сверка.'
                if p.get('retain_applied') else 'Изменение не применяется; требуется сверка.')
        warnings.append(f'Публикация VK №{p["id"]}: {cause}. {action}')
    return sorted(known.values(),key=lambda p:p['id']),warnings

def _explicit_other_group_revision(post, *, context=DEFAULT_CONTEXT):
    """A complete bulletin retargeted to a different group withdraws our scope."""
    if post.get('state')!='irrelevant' or has_external_content(post):
        return False
    try:
        parsed=parse_post(post)
    except (ValueError,TypeError,KeyError,OverflowError,OSError):
        return False
    return bool(parsed['operations'] and not parsed['unparsed'] and all(
        op['type'] in ('room','cancel','transfer','field_replacement')
        and not op['text_issues'] and op['groups'] and not op['subgroup']
        and all(re.fullmatch(r'[А-ЯЁA-Z]{2,}-[0-9]{3}',g) and g!=context.group for g in op['groups'])
        for op in parsed['operations']))


def guard_rejected_revisions(previous, candidate, prior_links, accepted_links, periods, *, context=DEFAULT_CONTEXT):
    """Retain the last version of an applied post when its revision fails proof.

    This does not treat the new content as authoritative or overwrite its timestamp.
    The original raw version stays replayable and the newer timestamp is separately
    recorded for the independent monitor. Ordinary deletions keep their own policy.
    """
    trusted={post_url(p):p for p in previous if isinstance(p,dict) and p.get('owner_id')==OWNER
             and type(p.get('id')) is int and in_semester(p,periods)}
    lost=set(prior_links)-set(accepted_links)
    result=[]
    alerts=[]
    for p in candidate:
        url=post_url(p)
        prior=trusted.get(url)
        if (url not in lost or not prior or p.get('state','active') not in ('active','irrelevant')
                or _explicit_other_group_revision(p, context=context)
                or all(prior.get(k)==p.get(k) for k in ('edited','text','attachments','copy_history'))):
            result.append(p)
            continue
        result.append({**prior,'state':'unavailable','unavailable_reason':'unverified_revision',
                       'retain_applied':True,'pending_edited':p.get('edited') or 0})
        alerts.append(f'Публикация VK №{p["id"]}: правка требует сверки; сохранено последнее подтверждённое изменение.')
    return result,alerts
