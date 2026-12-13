"""Reconcile serialized Cloud workflows with Actions history before allowing calls."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from scripts.domain import TZ
from scripts.vk_meter import load_state
from scripts.storage import write_json


def reconcile(state, mode, runs, current, now):
    # The cache can be evicted, stale or not saved after a cancelled job.
    # An unaccounted run costs at most one daily allocation per affected day.
    month = now.strftime('%Y-%m')
    seen = state.get('_accounted', [])
    if not isinstance(seen, list) or not all(isinstance(k, str) for k in seen):
        raise ValueError('bad history')
    if seen and '_usage' not in state:
        seen = []
    lost = state.get('_uncertain_days', [])
    if not isinstance(lost, list) or not all(isinstance(k, str) for k in lost):
        raise ValueError('bad history')
    days = {day for day in lost if day.startswith(month)}
    ids = {current}
    found = False
    for run in runs:
        key = f"{run['id']}:{run['run_attempt']}"
        started = datetime.fromisoformat(run['run_started_at']).astimezone(TZ)
        ended = datetime.fromisoformat(run['updated_at']).astimezone(TZ)
        if key == current:
            found = True
        if ended.strftime('%Y-%m') < month:
            continue
        ids.add(key)
        if key != current and key not in seen:
            days.update(d for d in (started.date().isoformat(), ended.date().isoformat())
                        if d.startswith(month))
        if key == current and run['run_attempt'] > 1:
            previous = f"{run['id']}:{run['run_attempt'] - 1}"
            if previous not in seen:
                days.add(now.date().isoformat())
    if not found:
        raise ValueError('incomplete history')
    state.setdefault('_usage', {})
    state['_accounted'] = sorted(ids)
    state['_uncertain_days'] = sorted(days)
    print('AI budget', mode, 'unverified days', len(days))


def main(mode):
    paths = {'shadow': '.hybrid-audit/results.json', 'control': '.vk-cloud/status.json'}
    path = Path(paths[mode])
    state = load_state(path)
    if state is None:
        raise SystemExit('Unreadable AI ledger')
    pages = json.load(sys.stdin)
    runs = [r for page in pages for r in page['workflow_runs']]
    if not pages or len(runs) != pages[0]['total_count']:
        raise SystemExit('Incomplete Actions history')
    current = os.environ['GITHUB_RUN_ID'] + ':' + os.environ['GITHUB_RUN_ATTEMPT']
    reconcile(state, mode, runs, current, datetime.now(TZ))
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, state)


if __name__ == '__main__':
    main(sys.argv[1])
