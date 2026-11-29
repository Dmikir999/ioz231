"""Read consecutive verified group snapshots from the schedule's own Git history."""
import json
import logging
import subprocess
from datetime import datetime

from scripts.domain import GROUP
from scripts.validation import validate_entries


def load_excel_history(root, current, periods):
    if not (root / '.git').exists() or current.get('group') != GROUP:
        return []

    def git(*args):
        return subprocess.check_output(
            ['git', '-C', str(root), *args], stderr=subprocess.DEVNULL, timeout=10,
        )

    def observation(snapshot):
        if (snapshot.get('group') != GROUP or snapshot.get('semester') != current['semester']
                or snapshot.get('warnings') or snapshot.get('source') != current['semester']['source']):
            raise ValueError('Несовместимая версия Excel')
        stamp = datetime.fromisoformat(snapshot['imported_at'])
        if stamp.utcoffset() is None:
            raise ValueError('Не указан часовой пояс')
        rows = validate_entries(snapshot['entries'], periods)
        if any(row.get('source') != 'base' or row.get('changed') or row.get('cancelled') for row in rows):
            raise ValueError('В снимке нет исходного расписания Excel')
        return stamp.timestamp(), rows

    timeline = []
    try:
        timeline.append(observation(current))
        previous_check = current.get('previous_excel_check', {})
        commits = git('log', '--first-parent', '-n', '64', '--format=%H', 'HEAD', '--', 'data/base.json')
        for commit in commits.decode('ascii').splitlines():
            snapshot = json.loads(git('show', commit + ':data/base.json'))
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
