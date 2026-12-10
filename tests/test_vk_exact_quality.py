import unittest
from scripts.vk_context_audit import exact_quality, goal_status

A = {'date': '2026-12-24', 'room': '3407'}
B = {'date': '2026-12-24', 'room': '3506'}

def row(id, changes, status='applicable'):
    return dict(id=id, changes=changes, status=status)

class ExactQualityTests(unittest.TestCase):
    def test_negatives_do_not_inflate_coverage(self):
        rows = [row(1, [A]), row(2, [], 'review')] + [row(i, [], 'missed') for i in range(3, 103)]
        labels = {'1': [A], '2': [B], **{str(i): [] for i in range(3, 103)}}
        q = exact_quality(rows, labels)
        self.assertEqual(q['complete_change_coverage'], .5)
        self.assertEqual(q['automatic_post_precision'], 1)
        self.assertEqual(q['counts']['negative_posts'], 100)

    def test_partial_and_duplicate_effects_fail_complete_match(self):
        q = exact_quality([row(1, [A]), row(2, [B, B])], {'1': [A, B], '2': [B]})
        self.assertEqual(q['complete_change_coverage'], 0)
        self.assertEqual(q['counts']['missing_effects'], 1)
        self.assertEqual(q['counts']['extra_effects'], 1)
        self.assertEqual(q['known_effect_recall'], 2/3)
        self.assertEqual(q['known_effect_precision'], 2/3)

    def test_unknown_and_outside_applications_are_not_credit(self):
        q = exact_quality([row(1, [A]), row(2, [B]), row(3, [])], {'1': [A], '2': None, '3': []}, ['outside'])
        self.assertEqual(q['complete_change_coverage'], 1)
        self.assertEqual(q['automatic_post_precision'], .25)
        self.assertEqual(q['counts']['unknown_automatic_posts'], 1)
        self.assertEqual(q['counts']['negative_automatic_posts'], 1)
        self.assertEqual(q['counts']['unlabeled_automatic_posts'], 1)

    def test_empty_and_unknown_samples_have_no_coverage(self):
        self.assertIsNone(exact_quality([], {})['complete_change_coverage'])
        q = exact_quality([row(1, [], 'review')], {'1': None})
        self.assertIsNone(q['complete_change_coverage'])
        self.assertIsNone(q['automatic_post_precision'])
        self.assertEqual(q['label_coverage'], 0)

    def test_effects_without_applicable_status_are_unsafe(self):
        q = exact_quality([row(1, [A], 'review')], {'1': [A]})
        self.assertEqual(q['counts']['incorrect_automatic_posts'], 1)
        self.assertEqual(q['complete_change_coverage'], 0)

    def test_duplicate_or_missing_evaluated_ids_raise(self):
        with self.assertRaises(ValueError):
            exact_quality([row(1, [A]), row(1, [A])], {'1': [A]})
        with self.assertRaises(ValueError):
            exact_quality([], {'1': [A]})
        with self.assertRaises(ValueError):
            exact_quality([row(2, [A])], {'1': [A]})

    def test_order_does_not_change_full_match(self):
        q = exact_quality([row(1, [B, A])], {'1': [A, B]})
        self.assertEqual(q['complete_change_coverage'], 1)
        self.assertEqual(q['automatic_post_precision'], 1)

    def test_goal_requires_enough_verified_positives(self):
        q = exact_quality([row(1, [A])], {'1': [A]})
        self.assertFalse(goal_status(q)['passed'])
        self.assertTrue(goal_status(q, min_positive=1)['passed'])

    def test_goal_rejects_unknown_and_false_automatic(self):
        q = exact_quality([row(1, [A]), row(2, [], 'review')], {'1': [A], '2': None})
        self.assertFalse(goal_status(q, min_positive=1)['passed'])
        q = exact_quality([row(1, [A]), row(2, [B])], {'1': [A], '2': []})
        self.assertFalse(goal_status(q, min_positive=1)['passed'])

    def test_goal_exact_90_percent_with_no_false_automatic(self):
        labels = {str(i): [A] for i in range(30)}
        rows = [row(i, [A]) if i < 27 else row(i, [], 'review') for i in range(30)]
        self.assertTrue(goal_status(exact_quality(rows, labels))['passed'])
        rows[26] = row(26, [], 'review')
        self.assertFalse(goal_status(exact_quality(rows, labels))['passed'])

if __name__ == '__main__':
    unittest.main()
