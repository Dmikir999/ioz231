"""Diagnose an overdue public timetable and request one bounded recovery run."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen
from uuid import uuid4

PUBLIC = 'https://dmikir999.github.io/ioz231/schedule.json'
REPO = 'Dmikir999/ioz231'
UPDATE_PATH = f'repos/{REPO}/actions/workflows/update.yml/runs'
RECOVERY_TAG = 'ioz231-recovery:'
ACTIVE = {'queued','in_progress','requested','pending','waiting'}
LATE = timedelta(minutes=60)
GRACE = timedelta(minutes=25)
FAILURES = {'failure','cancelled','timed_out','startup_failure','stale'}


def stamp(value):
    if not isinstance(value,str):
        raise ValueError('missing timestamp')
    parsed=datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError('missing timezone')
    return parsed.astimezone(timezone.utc)


def schedule_times(doc,now):
    if (not isinstance(doc,dict) or doc.get('group')!='ИОЗ-231' or doc.get('status')!='ok'
            or not isinstance(doc.get('entries'),list) or not doc['entries']
            or type(doc.get('source_live')) is not bool or type(doc.get('vk_ok')) is not bool):
        raise ValueError('unverified schedule')
    full=stamp(doc['sources_checked_at'])
    checked=stamp(doc['checked_at'])
    if full>checked or checked>now:
        raise ValueError('invalid schedule timestamps')
    return full,checked


def evaluate(public,committed,runs,recovery_runs,now):
    """Pure decision; incomplete or inconsistent evidence never starts a run."""
    try:
        full,_=schedule_times(public,now)
    except (ValueError,TypeError,KeyError):
        return {'state':'public_unavailable','dispatch':False}
    incident=sha256(full.isoformat().encode()).hexdigest()[:16]
    facts={'public_full_check':full.isoformat(),'incident':incident,'dispatch':False}
    if now-full<LATE:
        return {**facts,'state':'fresh'}
    try:
        main_full,main_checked=schedule_times(committed,now)
        if not isinstance(runs,list) or not isinstance(recovery_runs,list) or main_full<full:
            raise ValueError('incomplete evidence')
        for run in [*runs,*recovery_runs]:
            if (not isinstance(run,dict) or run.get('head_branch')!='main'
                    or run.get('status') not in ACTIVE|{'completed'}
                    or stamp(run.get('created_at'))>now):
                raise ValueError('runtime state unknown')
    except (ValueError,TypeError,KeyError):
        return {**facts,'state':'unverified'}
    if any(r['status'] in ACTIVE for r in [*runs,*recovery_runs]):
        return {**facts,'state':'already_running'}
    if main_full>full:
        cause='pages_behind'
    elif now-main_checked<GRACE and (not committed['source_live'] or not committed['vk_ok']):
        return {**facts,'state':'source_unavailable','excel_ok':committed['source_live'],'vk_ok':committed['vk_ok']}
    else:
        imports=[r for r in runs if r.get('event') in ('schedule','workflow_dispatch')]
        newest=max(imports,key=lambda r:stamp(r['created_at']),default=None)
        if newest and now-stamp(newest['created_at'])<GRACE:
            if newest.get('conclusion') not in FAILURES:
                return {**facts,'state':'recent_import'}
            cause='import_failed'
        else:
            cause='import_overdue'
    if any(r.get('display_title')==RECOVERY_TAG+incident for r in recovery_runs):
        return {**facts,'state':'recovery_already_requested','cause':cause}
    return {**facts,'state':cause,'dispatch':True}


def public_snapshot(now):
    request=Request(f'{PUBLIC}?watch={int(now.timestamp())}-{uuid4().hex}',
                    headers={'Accept':'application/json','Cache-Control':'no-cache'})
    with urlopen(request,timeout=12) as result:
        if result.geturl().split('?')[0]!=PUBLIC:
            raise ValueError('unexpected public endpoint')
        raw=result.read(3_000_001)
    if len(raw)>3_000_000:
        raise ValueError('oversized schedule')
    return json.loads(raw)


def list_runs(*,full=None):
    command=['gh','api','--method','GET',UPDATE_PATH,'-f','branch=main','-F','per_page=100']
    if full:
        command+=['-f','event=workflow_dispatch','-f','created=>='+full.strftime('%Y-%m-%dT%H:%M:%SZ')]
    doc=json.loads(subprocess.check_output(command,timeout=20))
    if (not isinstance(doc,dict) or not isinstance(doc.get('workflow_runs'),list)
            or type(doc.get('total_count')) is not int or doc['total_count']<0
            or len(doc['workflow_runs'])!=min(doc['total_count'],100)
            or full is not None and doc['total_count']>100):
        raise ValueError('incomplete workflow history')
    return doc['workflow_runs']


def inspect(now):
    try:
        public=public_snapshot(now)
        full,_=schedule_times(public,now)
    except (ValueError,TypeError,KeyError,OSError):
        return {'state':'public_unavailable','dispatch':False}
    if now-full<LATE:
        return evaluate(public,None,None,None,now)
    try:
        committed=json.loads(Path('docs/schedule.json').read_text(encoding='utf-8'))
        return evaluate(public,committed,list_runs(),list_runs(full=full),now)
    except (OSError,ValueError,subprocess.SubprocessError):
        return {'state':'unverified','dispatch':False}


def run(*,allow_dispatch):
    first=inspect(datetime.now(timezone.utc))
    if not first['dispatch'] or not allow_dispatch:
        return first
    latest=inspect(datetime.now(timezone.utc))
    if not latest['dispatch'] or latest.get('incident')!=first.get('incident'):
        return {**latest,'dispatch':False}
    command=['gh','workflow','run','update.yml','--repo',REPO,'--ref','main',
             '--raw-field','recovery_id='+latest['incident']]
    try:
        # A failed or uncertain send is not repeated in this watchdog run.
        subprocess.run(command,check=True,timeout=20,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except (OSError,subprocess.SubprocessError):
        return {**latest,'state':'request_unconfirmed','dispatch':False}
    return {**latest,'state':'recovery_requested','dispatch':False}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-dispatch',action='store_true')
    print(json.dumps(run(allow_dispatch=parser.parse_args().allow_dispatch),ensure_ascii=False))
