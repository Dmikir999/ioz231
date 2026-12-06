from datetime import datetime, timezone
import gzip
import json
import unittest
from unittest.mock import patch

from scripts import engine
from scripts.vk_first_check import classify, evaluate, first_tick
from scripts.vk_observation import public_original, replay
from tests import test_vk_retry_queue


class FirstCheckTests(unittest.TestCase):
    def setUp(self):
        self.stamp = int(datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc).timestamp())
        self.entry = dict(group='ИОЗ-231', date='2026-12-04', time='18:40', end='20:00',
                          subject='История', teacher='Иванова', kind='Практика', room='3200', cancelled=False)
        self.label = dict(id=1, date=self.stamp, in_scope=True, days={'2026-12-04': [self.entry]}, effects=[])
        self.schedule = dict(vk_ok=True, source_live=True, entries=[self.entry],
                             change_registry=[dict(post_id=1, status='confirmed')], change_history=[])

    def test_strict_rate_counts_misses_and_false_positives(self):
        labels = [dict(self.label, id=i) for i in range(1, 51)]
        labels.insert(0, dict(id=0, date=self.stamp, in_scope=False))
        manifest = dict(start='2026-12-04T00:00:00+00:00', through='2026-12-04T23:59:00+00:00',
                        source_verified=True, source='independent wall export', posts=labels)
        tick = first_tick(self.stamp)
        record = dict(trigger='schedule', run_id=100, started_epoch=tick, code_tree='frozen', originals=labels,
                      wall_checked=True, excel_live=True, schedule=self.schedule)
        stamp = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
        manifest['scheduled_runs'] = [dict(id=100, run_started_at=stamp(tick))]
        registry = self.schedule['change_registry']
        registry[:] = [dict(post_id=i, status='confirmed') for i in range(1, 47)]
        result = evaluate(manifest, [record])
        self.assertEqual((result['correct'], result['total'], result['passed']), (46, 50, True))
        registry.append(dict(post_id=47, status='confirmed'))
        missing_original = dict(record, originals=[p for p in labels if p['id'] != 47])
        unverified = evaluate(manifest, [missing_original])
        self.assertFalse(unverified['passed'])
        self.assertEqual(unverified['counts']['unverified_automatic'], 1)
        registry.pop()
        # A partial application must fail even when 46 other posts were correct.
        self.schedule['change_history'].append(dict(post_id=47))
        self.assertFalse(evaluate(manifest, [record])['passed'])
        self.schedule['change_history'].clear()
        # The later edit changes group scope. Score the original seen by this import.
        edited = dict(self.label, in_scope=False, edited=self.stamp + 3600)
        edited_manifest = dict(manifest, posts=[edited if p['id'] == 1 else p for p in labels])
        missing = evaluate(edited_manifest, [record])
        self.assertFalse(missing['passed'])
        self.assertEqual(missing['counts']['unknown_revision'], 1)
        edited['revisions'] = [dict(self.label, edited=0)]
        self.assertTrue(evaluate(edited_manifest, [record])['passed'])
        registry.pop()
        self.assertFalse(evaluate(manifest, [record])['passed'])
        registry.append(dict(post_id=46, status='confirmed'))
        registry.append(dict(post_id=0, status='applied'))
        self.assertFalse(evaluate(manifest, [record])['passed'])
        late_manifest = dict(manifest, scheduled_runs=[dict(id=100, run_started_at=stamp(tick+900))])
        late = evaluate(late_manifest, [dict(record, started_epoch=tick+900)])
        self.assertEqual(late['correct'], 0)
        self.assertEqual(late['first_observed_rate'], 46/50)
        self.assertEqual(late['rows'][1]['first_observed_outcome'], 'correct_automatic')
        self.assertFalse(late['rows'][1]['on_time'])
        self.assertEqual(late['counts']['false_positive'], 1)
        self.assertEqual(evaluate(manifest, [dict(record, trigger='workflow_dispatch')])['correct'], 0)
        self.assertFalse(evaluate(dict(manifest, source_verified=False), [record])['passed'])
        registry.pop()
        missing_first = dict(manifest, scheduled_runs=[dict(id=99, run_started_at=stamp(tick)),
                                                       dict(id=100, run_started_at=stamp(tick+30))])
        self.assertEqual(evaluate(missing_first, [record])['correct'], 0)
        self.assertFalse(evaluate({k:v for k,v in manifest.items() if k != 'scheduled_runs'}, [record])['passed'])
        self.assertFalse(evaluate(manifest, [dict(record, originals=labels+[dict(id=800, date=self.stamp)])])['passed'])

    def test_successful_public_check_reports_its_completion_separately(self):
        tick = first_tick(self.stamp)
        stamp = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
        record = dict(trigger='schedule', run_id=100, started_epoch=tick, code_tree='frozen',
                      originals=[self.label], wall_checked=True, excel_live=True, schedule=self.schedule)
        check = dict(name='Подтвердить доступность опубликованного расписания',
                     conclusion='success', completed_at=stamp(tick+900))
        deploy = dict(name='deploy', run_id=100, run_attempt=1, conclusion='success', steps=[check])
        inventory = [dict(id=100, run_started_at=stamp(tick), jobs=[deploy])]
        manifest = dict(start='2026-12-04T00:00:00+00:00', through='2026-12-04T23:59:00+00:00',
                        source_verified=True, source='archive', posts=[self.label], scheduled_runs=inventory)
        late = evaluate(manifest, [record])
        self.assertEqual((late['correct'], late['published_verified_correct_in_window']), (1, 0))
        self.assertFalse(late['rows'][0]['pages_verified_in_window'])
        check['completed_at'] = stamp(tick+120)
        on_time = evaluate(manifest, [record])
        self.assertEqual((on_time['published_evidence_total'], on_time['published_verified_rate']), (1, 1))
        check['conclusion'] = 'skipped'
        skipped = evaluate(manifest, [record])
        self.assertEqual(skipped['published_evidence_total'], 0)
        self.assertIsNone(skipped['published_verified_rate'])

    def test_exact_effect_includes_before_after_and_collateral_changes(self):
        before = dict(self.entry, room='3199')
        after = self.entry
        event = dict(lesson_id='one', post_id=1, before=before, after=after)
        self.schedule['change_history'] = [event]
        label = dict(self.label, effects=[event])
        self.assertEqual(classify(label, self.schedule), 'correct_automatic')
        wrong_before = dict(event, before=dict(before, room='9999'))
        self.assertEqual(classify(dict(label, effects=[wrong_before]), self.schedule), 'incorrect_automatic')
        self.assertEqual(classify(dict(label, days={'2026-12-04': []}), self.schedule), 'incorrect_automatic')
        self.assertEqual(classify(dict(label, edited=10), self.schedule), 'unverified_automatic')

    def test_production_receipt_replays_unfiltered_originals(self):
        fixture = test_vk_retry_queue.QueueImporterTests('test_post_edit_is_retried_without_extra_changes')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        item = fixture.bulletin()
        path = fixture.root / 'vk.json.gz'
        other = dict(item, id=item['id']+1, text='Для другой группы')
        with patch.dict('os.environ', VK_OBSERVATION_PATH=str(path)), patch.object(engine, 'datetime') as clock:
            clock.now.return_value = datetime.fromtimestamp(item['date'] + 10, timezone.utc)
            clock.combine = datetime.combine
            clock.min = datetime.min
            result = fixture.run_import([item, other])
        with gzip.open(path, 'rt') as stream:
            receipt = json.load(stream)
        self.assertEqual({p['id'] for p in receipt['originals']}, {item['id'], other['id']})
        self.assertEqual(receipt['schedule'], result)
        rebuilt = replay(receipt)
        for key in ('entries', 'change_registry', 'change_history', 'notices', 'applied_change_links'):
            self.assertEqual(rebuilt[key], result[key])

    def test_media_references_preserve_text_without_access_keys(self):
        item = public_original(dict(id=1, copy_history=[dict(text='Перенос')], attachments=[
            {'type':'doc','doc':dict(id=2, owner_id=-10, title='Расписание', access_key='private', url='private')}]))
        self.assertEqual(item['copy_history'][0]['text'], 'Перенос')
        self.assertEqual(item['attachments'], [dict(type='doc', id=2, owner_id=-10, title='Расписание')])
