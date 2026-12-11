"""Read consecutive verified group snapshots from the schedule's own Git history."""
from io import BytesIO
import json
import logging
import subprocess
from datetime import datetime

from scripts.domain import GROUP
from scripts.validation import validate_entries


def _historical_snapshots(root, path='data/base.json'):
    def git(*args, input=None):
        return subprocess.check_output(
            ['git', '-C', str(root), *args], input=input, stderr=subprocess.DEVNULL, timeout=10,
        )

    commits = git('log', '--first-parent', '-n', '64', '--format=%H', 'HEAD', '--', path).splitlines()
    # Read a few blobs per process. Stop fetching once the evidence chain ends.
    for offset in range(0, len(commits), 8):
        batch = commits[offset:offset + 8]
        queries = b''.join(commit + b':' + path.encode() + b'\n' for commit in batch)
        stream = BytesIO(git('cat-file', '--batch', input=queries))
        for _ in batch:
            header = stream.readline().split()
            if len(header) != 3 or header[1] != b'blob':
                raise ValueError('Не найдена версия Excel в истории Git')
            size = int(header[2])
            if size < 0:
                raise ValueError('Некорректный размер снимка Excel')
            blob = stream.read(size)
            if len(blob) != size or stream.read(1) != b'\n':
                raise ValueError('Неполная версия Excel в истории Git')
            yield json.loads(blob)


def load_excel_history(root, current, periods, *, group=GROUP, path='data/base.json'):
    if not (root / '.git').exists() or current.get('group') != group:
        return []

    def observation(snapshot):
        if (snapshot.get('group') != group or snapshot.get('semester') != current['semester']
                or snapshot.get('warnings') or snapshot.get('source') != current['semester']['source']):
            raise ValueError('Несовместимая версия Excel')
        stamp = datetime.fromisoformat(snapshot['imported_at'])
        if stamp.utcoffset() is None:
            raise ValueError('Не указан часовой пояс')
        rows = validate_entries(snapshot['entries'], periods, group=group)
        if any(row.get('source') != 'base' or row.get('changed') or row.get('cancelled') for row in rows):
            raise ValueError('В снимке нет исходного расписания Excel')
        return stamp.timestamp(), rows

    timeline = []
    try:
        timeline.append(observation(current))
        previous_check = current.get('previous_excel_check', {})
        for snapshot in (_historical_snapshots(root) if path == 'data/base.json' else _historical_snapshots(root, path)):
            stamp, rows = observation(snapshot)
            later_stamp, later_rows = timeline[-1]
            if stamp == later_stamp and rows == later_rows:
                continue
            if stamp >= later_stamp:
                # Earlier imports sometimes reused a stamp when the schema changed.
                # Keep only observations strictly newer than both disputed versions.
                timeline = [item for item in timeline if item[0] > stamp]
                break
            if (previous_check and previous_check.get('sha256') == snapshot.get('sha256')
                    and previous_check.get('imported_at') == snapshot['imported_at']):
                checked = datetime.fromisoformat(previous_check['checked_at'])
                if checked.utcoffset() is not None and stamp < checked.timestamp() < later_stamp:
                    timeline.append((checked.timestamp(), rows))
            timeline.append((stamp, rows))
            previous_check = snapshot.get('previous_excel_check', {})
    except (KeyError, ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as exc:
        # Keep only the uninterrupted, validated suffix ending in the current state.
        logging.getLogger('ioz231').debug('Excel history stopped: %s', type(exc).__name__)
    return list(reversed(timeline))
