"""Small change detector. Commit a digest only with a fresh, complete import."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import sys
from urllib.request import urlopen
from scripts.vk_source import OWNER, request

STATE = Path('data/source-probe.json')
FILES = [Path('docs/schedule.json'), Path('docs/schedules/ioz232.json'), Path('docs/schedules/iyaz231.json')]


def fingerprint(wall, excel):
    if not wall['items'] or not excel['hash'] or not excel['size']:
        raise ValueError('incomplete')
    posts = []
    for p in wall['items']:
        attachments = [(a['type'], a.get(a['type'], {}).get('id')) for a in p.get('attachments', [])]
        posts.append([p['id'], p['date'], p.get('edited'), p.get('text'), attachments])
    return hashlib.sha256(json.dumps([wall['count'], posts, excel['hash'], excel['size'], excel['mtime']]).encode()).hexdigest()


def probe(tmp):
    now = datetime.now(timezone.utc).timestamp()
    try:
        with urlopen('https://cloud.mail.ru/api/v2/file?weblink=TKBt%2FbHWaZqMQA', timeout=10) as res:
            excel = json.loads(res.read(100000))['body']
        digest = fingerprint(request('wall.get', {'owner_id': OWNER, 'count': 100}), excel)
        tmp.write_text(json.dumps(dict(digest=digest, at=now))+'\n')
        old = json.loads(STATE.read_text())
        if old['digest'] != digest or not 0 <= now-old['at'] < 1800:
            return True
        with urlopen('https://dmikir999.github.io/ioz231/published.json?t='+str(int(now)), timeout=8) as res:
            published = json.loads(res.read(4096))
        return any(published.get(d['group']) != d['checked_at'] for d in map(lambda f: json.loads(f.read_text()), FILES))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError):
        return True


def record(tmp):
    if not tmp.exists():
        return
    for f in FILES:
        d = json.loads(f.read_text())
        if not (d.get('source_live') and d.get('vk_ok') and d.get('status') == 'ok' and
                datetime.fromisoformat(d['checked_at']).timestamp() >= json.loads(tmp.read_text())['at']):
            return
    STATE.write_bytes(tmp.read_bytes())


if __name__ == '__main__':
    tmp = Path(os.environ['RUNNER_TEMP']) / 'source-digest.json'
    if 'record' in sys.argv:
        record(tmp)
    else:
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print('needed='+str(probe(tmp)).lower(), file=out)
