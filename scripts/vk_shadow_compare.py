"""Replay a captured normal import in an isolated checkout and compare academic outcomes."""
import argparse
import gzip
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--require-identical', action='store_true')
    args = parser.parse_args()
    root = args.checkout.resolve()
    if not (root/'scripts/import_plan.py').is_file():
        raise SystemExit('Нужно указать рабочую копию обработчика')
    sys.path.insert(0, str(root))
    from scripts.vk_observation import replay
    with gzip.open(args.receipt, 'rt', encoding='utf-8') as stream:
        record = json.load(stream)
    if not record['wall_checked'] or not record['excel_live'] or not record['schedule'].get('vk_ok'):
        raise SystemExit('Оба источника должны быть доступны для сравнения')
    observed = record['schedule']
    rebuilt = replay(record)
    keys = ('entries', 'applied_change_links', 'change_history', 'notices', 'change_registry')
    differences = [k for k in keys if observed[k] != rebuilt[k]]
    def by_id(schedule):
        return {r['post_id']: r for r in schedule['change_registry']}
    prior, now = by_id(observed), by_id(rebuilt)
    print(json.dumps(dict(observed_revision=record['revision'], workbook=record['inputs']['excel'].get('workbook_sha256'),
                          originals=len(record['inputs']['wall']), entries=len(rebuilt['entries']),
                          different_fields=differences, applied=rebuilt['applied_change_links'],
                          changed_registry=[dict(id=i, before=prior.get(i, {}).get("status"), after=now.get(i, {}).get("status"))
                                            for i in sorted(prior.keys() | now.keys()) if prior.get(i) != now.get(i)]),
                     ensure_ascii=False))
    if args.require_identical and differences:
        raise SystemExit('Контрольный обработчик не воспроизвёл сохранённый результат')


if __name__ == '__main__':
    main()
