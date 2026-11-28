"""Rebuilds the published ИОЗ-231 schedule with conservative VK post updates."""
from __future__ import annotations
import hashlib
import json
import logging
import os
import re
from datetime import datetime, date, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from scripts.xlsx_reader import parse_xlsx
from scripts.domain import (GROUP, TZ, MAIL, VK, GROUP_RE, ANY_GROUP_RE, DATE_RE, TIME_RE,
                            MONTH_RE, WEEKDAYS, PAIR_TIMES, _norm, _target, parse_dates, parse_time, _set_room)
from scripts.legacy_vk import detect_change, apply_changes, apply_numbered_transfer, teacher_room_change
from scripts.validation import validate_entries, check_import_size, check_times
from scripts.storage import read_json, write_json

ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'data'
DOCS=ROOT/'docs'
LOG=logging.getLogger('ioz231')
logging.basicConfig(level=logging.INFO,format='%(levelname)s: %(message)s')


def _json_get(url,params=None):
    if params:url+='?'+urlencode(params)
    req=Request(url,headers={'User-Agent':'IOZ231Schedule/2.0 (university timetable)','Accept':'application/json'})
    with urlopen(req,timeout=28) as resp:
        return json.load(resp)


def _download(url):
    req=Request(url,headers={'User-Agent':'Mozilla/5.0 IOZ231Schedule/2.0'})
    with urlopen(req,timeout=40) as resp:
        blob=resp.read(5_000_000)
    if blob[:2]!=b'PK':raise ValueError('Ссылка вернула HTML или другой формат вместо XLSX')
    return blob


def _mail_download_hosts(dispatcher):
    """Extract ephemeral download endpoints from Mail's dispatcher response."""
    raw=(dispatcher.get('body') or {}).get('weblink_get') or []
    if isinstance(raw,(str,dict)):
        raw=[raw]
    hosts=[]
    for item in raw:
        host=item.get('url','') if isinstance(item,dict) else item
        if isinstance(host,str) and host.startswith('https://'):
            hosts.append(host.rstrip('/'))
    return hosts


def fetch_mail_xlsx(source, validate=None):
    from scripts.mail_recovery import recover
    direct=os.getenv('XLSX_DIRECT_URL','').strip() if source==MAIL else ''
    return recover(source,validate=validate,direct=direct)


def fetch_vk_posts():
    token=os.getenv('VK_TOKEN','').strip()
    if not token:raise RuntimeError('Не задан VK_TOKEN: посты ВКонтакте автоматически не проверяются')
    js=_json_get('https://api.vk.com/method/wall.get',
                {'domain':'dekanat_ign','count':100,'access_token':token,'v':'5.199'})
    if 'error' in js:raise RuntimeError('VK API: '+str(js['error'].get('error_msg','неизвестная ошибка')))
    return js.get('response',{}).get('items',[])


def run():
    DATA.mkdir(parents=True,exist_ok=True);DOCS.mkdir(parents=True,exist_ok=True)
    now=datetime.now(TZ)
    base=read_json(DATA/'base.json',{})
    config = json.loads((ROOT/'semester.json').read_text(encoding='utf-8'))
    source = config['source'].strip().rstrip('/')
    if not re.fullmatch(r'https://cloud\.mail\.ru/public/[\w-]+/[\w-]+', source):
        raise ValueError('Укажите публичную ссылку Облака Mail на файл XLSX')
    periods = [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in config['periods']]
    if not periods or any(a > b for a, b in periods) or any(
        previous[1] >= current[0] for previous, current in zip(periods, periods[1:])
    ) or (periods[-1][1] - periods[0][0]).days >= 365:
        raise ValueError('Проверьте порядок и границы учебных периодов')
    switching = config != base.get('semester')
    entries=base.get('entries',[])
    if base.get('group')!=GROUP:entries=[]
    warnings=[];errors=[];source_live=False
    try:
        def validate(blob):
            live,parse_warnings=parse_xlsx(blob, config['sheet'], periods)
            live = validate_entries(live, periods)
            if not switching:
                check_import_size(entries, live)
            if switching and parse_warnings:
                raise ValueError('Проверьте новую таблицу: ' + '; '.join(parse_warnings[:3]))
            return live,parse_warnings
        blob=fetch_mail_xlsx(source,validate=validate)
        live,parse_warnings=validate(blob)
        entries=live;warnings.extend(parse_warnings);source_live=True
        checksum=hashlib.sha256(blob).hexdigest()
        # Save a GROUP-ONLY cached version, never the entire XLSX of other students.
        new_base={'group':GROUP,'source':source,'source_sheet':config['sheet'],'semester':config,'sha256':checksum,
                  'imported_at':now.isoformat(),'entries':entries,'warnings':warnings}
        if switching or base.get('sha256')!=checksum or base.get('entries') != entries:
            write_json(DATA/'base.json', new_base)
            LOG.info('Updated source XLSX from Cloud Mail: %d lessons',len(entries))
    except Exception as exc:
        if switching:
            raise RuntimeError('Семестр не подключён. Сохранена предыдущая публикация: ' + str(exc)) from exc
        errors.append('Источник Excel: '+str(exc))
        if not entries:LOG.error('No verified baseline and Mail unavailable: %s',exc)
        else:LOG.warning('Using saved verified baseline: %s',exc)
        warnings.extend(base.get('warnings',[]))
    posts_history=read_json(DATA/'posts.json',{'group':GROUP,'items':[]})
    known={str(x['id']):x for x in posts_history.get('items',[]) if isinstance(x,dict) and 'id' in x}
    vk_ok=False
    try:
        new_posts=fetch_vk_posts();vk_ok=True
        # Retain posts relating to ИОЗ-231 even if they fall out of the latest VK feed.
        for post in new_posts:
            if _target(post.get('text','')):
                known[str(post['id'])]={
                    'id':post['id'], 'owner_id':post.get('owner_id',0),
                    'date':post.get('date',0),'edited':post.get('edited',0),
                    'text':post.get('text',''),
                    'attachments':[{'type':a.get('type','')} for a in post.get('attachments',[])]
                }
        relevant=list(known.values())
        history={'group':GROUP,'items':relevant}
        if history!=posts_history:
            write_json(DATA/'posts.json', history)
    except Exception as exc:
        errors.append('VK: '+str(exc))
        relevant=list(known.values())
        LOG.warning('VK unavailable: %s',exc)
    # Only the verified production adapter can modify published VK lesson rows.
    from scripts.vk_production import apply_verified_changes
    processed,notices,applied=apply_verified_changes(entries,relevant,periods)
    processed=validate_entries(processed,periods)
    # Preserve the daily legacy version stamp, while publishing exact source check times.
    old=read_json(DOCS/'schedule.json',{})
    day=now.date().isoformat()
    stamp=old.get('updated_at') or now.isoformat()
    if not stamp.startswith(day):stamp=now.isoformat()
    payload={'group':GROUP,'updated_at':stamp,**check_times({} if switching else old,now,source_live,vk_ok),'source':source,'vk':VK,
             'semester_start':periods[0][0].isoformat(),'semester_end':periods[-1][1].isoformat(),
             'periods':config['periods'],
             'status':'ok' if entries else 'unavailable',
             'source_ok':bool(entries),'source_live':source_live,'vk_ok':vk_ok,
             'entries':processed,'notices':notices,
             'applied_change_links':sorted(set(applied)),
             'warnings':warnings,'errors':errors}
    destination=DOCS/'schedule.json'
    write_json(destination, payload)
    LOG.info('Loaded %d ИОЗ-231 lessons, %d applied changes, %d review notices',len(entries),len(applied),len(notices))
    if not entries:raise SystemExit('Не найдено безопасного расписания ИОЗ-231')


if __name__=='__main__':run()
