import json
from pathlib import Path
import unittest
from datetime import date, datetime, timezone
from scripts.engine import GROUP, validate_entries, check_import_size, check_times


class PublicationValidationTests(unittest.TestCase):
    def setUp(self):
        self.periods = [(date(2026, 11, 1), date(2026, 12, 30))]
        self.row = dict(group=GROUP, date='2026-11-28', time='15:40',
                        end='17:00', subject='История', id='test-1')

    def test_valid_and_unknown_end(self):
        self.assertEqual(validate_entries([self.row], self.periods), [self.row])
        self.assertEqual(len(validate_entries([{**self.row, 'end': ''}], self.periods)), 1)

    def test_invalid_rows(self):
        for change in ({'date': '2026-11-31'}, {'date': '2027-01-01'},
                       {'time': '25:00'}, {'end': '15:00'}, {'subject': ' '},
                       {'group': 'ИОЗ-232'}, {'cancelled': 'false'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_entries([{**self.row, **change}], self.periods)
        with self.assertRaises(ValueError):
            validate_entries([], self.periods)

    def test_duplicates_and_parallel_lessons(self):
        self.assertEqual(len(validate_entries([self.row, dict(self.row)], self.periods)), 1)
        with self.assertRaises(ValueError):
            validate_entries([self.row, {**self.row, 'subject': 'Логика'}], self.periods)
        with self.assertRaises(ValueError):
            validate_entries([self.row, {**self.row, 'id': 'test-2'}], self.periods)
        self.assertEqual(len(validate_entries([{**self.row, 'parallel_id': 'p'}, {**self.row, 'id': 'test-2', 'parallel_id': 'p'}], self.periods)), 2)

    def test_shared_import_contract(self):
        cases = json.loads(Path(__file__).with_name('entry_contract.json').read_text())
        for sample in cases:
            with self.subTest(case=sample['case']):
                first = {**self.row, 'id': 'a', **sample['changes']}
                rows = [first]
                if 'second' in sample:
                    rows.append({**first, **sample['second']})
                if sample['imported'] is None:
                    with self.assertRaises(ValueError):
                        validate_entries(rows, self.periods)
                else:
                    self.assertEqual(len(validate_entries(rows, self.periods)), sample['imported'])

    def test_sudden_loss(self):
        check_import_size([0] * 100, [0] * 90)
        with self.assertRaises(ValueError):
            check_import_size([0] * 100, [0] * 50)

    def test_source_check_times_do_not_advance_on_failure(self):
        now = datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)
        old = {'sources_checked_at': 'prior', 'vk_checked_at': 'prior-vk'}
        partial = check_times(old, now, True, False)
        self.assertEqual(partial['sources_checked_at'], 'prior')
        self.assertEqual(partial['vk_checked_at'], 'prior-vk')
        self.assertEqual(partial['excel_checked_at'], now.isoformat())
        self.assertEqual(check_times(old, now, True, True)['sources_checked_at'], now.isoformat())


if __name__ == '__main__':
    unittest.main()
