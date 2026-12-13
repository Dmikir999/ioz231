"""Bound each serialized workflow independently. Store counters only, never prompts."""
import hashlib
import json
import logging
import time
from datetime import datetime, date
from pathlib import Path

from scripts.domain import TZ
from scripts.storage import write_json

LOG = logging.getLogger('ioz231')
# (requests/day, requests/month, tokens/day, tokens/month). Independent partitions.
LIMITS = {'live': (4, 40, 24000, 240000), 'shadow': (10, 100, 55000, 550000),
          'control': (2, 20, 12000, 120000)}
WINDOWS = ('day', 'month')
COUNTERS = ('calls', 'input', 'output', 'unknown', 'reserved')


class QuotaExceeded(OSError):
    pass


def algorithm_id():
    digest = hashlib.sha256()
    for module in ('vk_language', 'vk_live', 'vk_hybrid', 'vk_cloudru', 'vk_ai',
                   'vk_meter', 'group_context', 'vk_reconcile'):
        digest.update(Path(__file__).with_name(module + '.py').read_bytes())
    return digest.hexdigest()


REVISION = algorithm_id()


def reject_constant(_):
    raise ValueError("nonfinite cache value")


def load_state(path):
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(), parse_constant=reject_constant)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    LOG.warning('AI cache unreadable, skipping remote calls')
    return None


def retry(previous, reason):
    attempts = previous.get('attempts', 0) if isinstance(previous, dict) else 0
    count = (attempts if type(attempts) is int and 0 <= attempts <= 3 else 0) + 1
    return dict(reason=reason, attempts=count,
                after=int(time.time()) + (6*3600 if count == 1 else 24*3600))


def due(entry):
    if entry is None or entry is False:
        return True
    return (isinstance(entry, dict) and type(entry.get('attempts')) is int
            and 1 <= entry['attempts'] < 3 and type(entry.get('after')) is int
            and entry['after'] <= time.time())


class Meter:
    def __init__(self, mode, state, path=None):
        self.mode, self.state, self.path = mode, state, path
        self.limits = LIMITS[mode]
        self.pending = None

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_json(self.path, self.state)

    def throttle(self, header):
        # This is per workflow. Do not sleep inside the production import.
        seconds = 900
        if isinstance(header, str) and header.isascii() and header.isdigit() and len(header) <= 8:
            seconds = max(seconds, int(header))
        self.state['_not_before'] = int(time.time()) + seconds
        self.save()

    def reserve(self, body, max_tokens):
        after = self.state.get('_not_before', 0)
        if type(after) is not int or after > time.time():
            raise QuotaExceeded('cooldown')
        # Conservative UTF-8 envelope, including chat framing. Retain it when usage is absent.
        # Cloud.ru usage includes generated tokens beyond the visible answer.
        bound = len(body) + max(4096, max_tokens) + 256
        now = datetime.now(TZ)
        keys = (now.strftime('%Y-%m-%d'), now.strftime('%Y-%m'))
        record = self.state.get('_usage', {})
        if not isinstance(record, dict) or (record and set(record) != set(WINDOWS)):
            raise QuotaExceeded('ledger')
        next_record = {}
        for i, (window, key) in enumerate(zip(WINDOWS, keys)):
            row = record.get(window, {})
            if not isinstance(row, dict) or (record and (
                    not isinstance(row.get('key'), str) or row['key'] > key or
                    any(type(row.get(k)) is not int or row[k] < 0 for k in COUNTERS))):
                raise QuotaExceeded('ledger')
            if row:
                try:
                    parsed = date.fromisoformat(row['key'] + ('-01' if window == 'month' else ''))
                    if not parsed.isoformat().startswith(row['key']) or len(row['key']) != len(key):
                        raise ValueError
                except ValueError:
                    raise QuotaExceeded('ledger') from None
            if row.get('key') != key:
                row = dict.fromkeys(COUNTERS, 0)
                row['key'] = key
            row = dict(row)
            spent = row['input'] + row['output'] + row['reserved']
            lost = self.state.get('_uncertain_days', [])
            if not isinstance(lost, list) or any(type(day) is not str for day in lost):
                raise QuotaExceeded('ledger')
            days = sum(day.startswith(key) for day in set(lost))
            if (row['calls'] + days * self.limits[0] >= self.limits[i]
                    or spent + bound + days * self.limits[2] > self.limits[i+2]):
                raise QuotaExceeded(window)
            row['calls'] += 1
            row['reserved'] += bound
            row['unknown'] += 1
            next_record[window] = row
        self.state['_usage'] = next_record
        self.pending = bound
        self.save()

    def settle(self, usage):
        if not isinstance(usage, dict) or self.pending is None:
            return
        a, b = usage.get('prompt_tokens'), usage.get('completion_tokens')
        if any(type(n) is not int or n < 0 for n in (a, b)) or a == 0:
            return
        for row in self.state['_usage'].values():
            row['input'] += a
            row['output'] += b
            row['unknown'] -= 1
            row['reserved'] -= self.pending
        self.pending = None
        self.save()
        LOG.info('AI %s input=%d output=%d', self.mode, a, b)
