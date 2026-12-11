"""Skip a scheduled Pages upload only when the deployed snapshot and build match."""
from pathlib import Path
import json
import re
import sys
from urllib.request import Request, urlopen
from time import time

SITE=Path(__file__).resolve().parent.parent/'_site'
PUBLIC='https://dmikir999.github.io/ioz231/'
BUILD=re.compile(r'<meta name="app-build" content="([a-f0-9]{16})">')
LIMIT=2_000_000


def fetch(path):
    req=Request(PUBLIC+path+'?verify='+str(time()),headers={'Cache-Control':'no-cache','User-Agent':'IOZ231-publish-check'})
    with urlopen(req,timeout=8) as response:
        body=response.read(LIMIT+1)
        if len(body)>LIMIT:raise ValueError('Response too large')
        return body


def matches(index, schedule, published_index, published_schedule):
    local=BUILD.search(index)
    remote=BUILD.search(published_index)
    return bool(local and remote and local.group(1)==remote.group(1) and
                json.loads(schedule)==json.loads(published_schedule))


def main():
    try:
        same=matches((SITE/'index.html').read_text(encoding='utf-8'),
                     (SITE/'schedule.json').read_bytes(),
                     fetch('index.html').decode('utf-8'),fetch('schedule.json'))
        for path in sorted((SITE/'schedules').glob('*.json')):
            same = same and json.loads(path.read_bytes()) == json.loads(fetch('schedules/'+path.name))
    except (OSError, ValueError, UnicodeError):
        same=False
    print('Published build and data match' if same else 'Publication needed')
    return 0 if same else 1


if __name__=='__main__':sys.exit(main())
