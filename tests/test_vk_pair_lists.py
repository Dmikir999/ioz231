import unittest
from scripts.vk_language import pair_numbers,parse_post

class PairListTests(unittest.TestCase):
    def test_real_20151_both_pairs_are_preserved(self):
        item=dict(date=1789100000,text=('Группа РЛ-252.4, РЛ-252.5\n'
             '16.09, 30.09 (среда) назначены занятия Ст. преп. В.В. Тарапаты на I и IV парах'))
        parsed=parse_post(item)
        self.assertFalse(parsed['unparsed'])
        self.assertEqual(len(parsed['operations']),2)
        self.assertEqual([o['destination_pairs'] for o in parsed['operations']],[[1,4],[1,4]])
        self.assertTrue(all(o['groups']==['РЛ-252.4','РЛ-252.5'] for o in parsed['operations']))

    def test_lists_can_include_ranges_without_losing_first_pair(self):
        self.assertEqual(pair_numbers('на I, III-IV и VI парах'),[1,3,4,6])
        self.assertEqual(pair_numbers('на 1 и 4 парах'),[1,4])
        self.assertEqual(pair_numbers('на I-II и IV-V парах'),[1,2,4,5])
        with self.assertRaises(ValueError):pair_numbers('на IV-II и V парах')

    def test_non_pair_numbers_and_quoted_titles_do_not_become_pairs(self):
        self.assertEqual(pair_numbers('в аудиториях 1 и 4'),[])
        self.assertEqual(pair_numbers('дисциплина «I и IV пары» на V паре'),[5])
        self.assertEqual(pair_numbers('13.04 и 15.04 на VI паре'),[6])
