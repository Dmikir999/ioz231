"""Different rows keep their own academic scope and supporting statement."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class ScopedBlockTests(unittest.TestCase):
    def test_common_transfer_and_explicit_tagged_transfer_remain_separate(self):
        item = post('#ИОЗ_231, #ИОЗ_222 — лекция проф. Токаревой перенесена со среды 22.04 '
                    'на среду 20.05, V пара, ауд. 3210. Занятие доц. Калабуховой у группы '
                    '#ИОЗ_222 перенесено со среды 22.04 на среду 06.05, V пара, ауд. 3213.')
        item['date'] = 1777000000
        result = parse_post(item)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(op['groups'], op['destination_dates'], op['rooms']) for op in result['operations']],
                         [(['ИОЗ-231', 'ИОЗ-222'], ['2026-05-20'], ['3210']),
                          (['ИОЗ-222'], ['2026-05-06'], ['3213'])])
        self.assertTrue(result['requires_review'])
        other = dict(item, text=item['text'].replace('у группы #ИОЗ_222', 'у группы #ИОЗ_242'))
        self.assertTrue(parse_post(other)['unparsed'])
        self.assertFalse(parse_post(other)['operations'])

    def test_compound_subgroup_transfers_and_additions_keep_separate_slots(self):
        item = post('#ИОЗ_231 — занятия доц. Рубановой для 1-й подгруппы перенесены '
                    'с пятницы 27.11 на пятницу 18.12, ауд. 3503, а для 2-й подгруппы '
                    'с пятницы 04.12 на пятницу 18.12, VII-VIII пары, ауд. 3503 + доставлены '
                    'занятия для 1-й подгруппы на IV пару в пятницу 20.11, ауд. 3504, и для '
                    '2-й подгруппы на VII пару в пятницу 04.12, ауд. 3503.')
        report = parse_post(item)
        self.assertFalse(report['unparsed'])
        self.assertEqual([(o['type'], o['subgroup'], o['source_dates'], o['destination_dates'],
                           o['destination_pairs'], o['rooms']) for o in report['operations']],
                         [('transfer', 'подгруппа 1', ['2026-11-27'], ['2026-12-18'], [], ['3503']),
                          ('transfer', 'подгруппа 2', ['2026-12-04'], ['2026-12-18'], [7, 8], ['3503']),
                          ('scheduled', 'подгруппа 1', [], ['2026-11-20'], [4], ['3504']),
                          ('scheduled', 'подгруппа 2', [], ['2026-12-04'], [7], ['3503'])])
        rows = [lesson('2026-11-27', '18:40', 'Доц. Рубанова')]
        result, review = reconcile(rows, item)
        self.assertEqual((result, review['status']), (rows, 'review'))

    def test_short_group_name_requires_unique_explicit_heading(self):
        item = post('#СОЦ_251, #ИОЗ_231 — занятия доц. Кокаревой переносятся с субботы 23.05 '
                    'на понедельник 01.06: I-II пары для группы СОЦ, III-IV пары для группы ИОЗ-231. Ауд. 3213.')
        item['date'] = 1779600000
        parsed = parse_post(item)
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['groups'], o['destination_pairs'], o['rooms']) for o in parsed['operations']],
                         [(['СОЦ-251'], [1, 2], []), (['ИОЗ-231'], [3, 4], ['3213'])])
        for label in ('#СОЦ_251, #СОЦ_252, #ИОЗ_231', '#ИСТ_251, #ИОЗ_231'):
            ambiguous = dict(item, text=item['text'].replace('#СОЦ_251, #ИОЗ_231', label))
            result = parse_post(ambiguous)
            self.assertFalse(result['operations'])
            self.assertTrue(result['requires_review'])

    def test_plural_scope_and_trailing_subgroup_qualifier(self):
        multi = post('#ИОЗ_231, подгруппы 3 и 5 — занятия асс. Андреева перенесены '
                     'с вторника 08.12 на понедельник 07.12 в той же последовательности, ауд. 3404.')
        op, = parse_post(multi)['operations']
        self.assertEqual(op['subgroup'], 'подгруппы 3, 5')
        shared = post('#ИОЗ_231, #ИОЗ_252, подгруппа 2 — на III паре в среду 11.11 '
                      'пройдёт занятие ст.пр. Тарапаты.')
        operations = parse_post(shared)['operations']
        self.assertEqual([(op['groups'], op['subgroup']) for op in operations],
                         [(['ИОЗ-231'], 'подгруппа 2'), (['ИОЗ-252'], 'подгруппа 2')])
        rows = [lesson('2026-11-11', '15:40', 'Ст.пр. Тарапаты')]
        result, report = reconcile(rows, shared)
        self.assertEqual((result, report['status']), (rows, 'review'))

    def test_parallel_appointments_keep_each_room_with_its_teacher(self):
        item = post('#ИОЗ_231 — занятия 03.12 занятия доц. Яковлевой и асс. Забабуркиной '
                    'пройдут на I паре (ауд. 2204 и 2207 соответственно), а занятия '
                    'доц. Зверева пройдут на II-III парах (ауд. 3304).')
        parsed = parse_post(item)
        self.assertEqual([(o['teachers'], o['destination_pairs'], o['rooms'])
                          for o in parsed['operations']],
                         [(['Яковлевой'], [1], ['2204']), (['Забабуркиной'], [1], ['2207']),
                          (['Зверева'], [2, 3], ['3304'])])
        self.assertTrue(parsed['requires_review'])

    def test_real_mixed_room_bulletin_does_not_cross_group_boundaries(self):
        # VK wall -70091881, post 20399. Two labels share the same printed line.
        text=('🦢 Изменение аудиторий на понедельник, 9 ноября:\n\n'
              '#РЛ_222, подгруппа 4 — занятия ст.пр. Сидоровой в ауд. 3407.\n'
              '#РЛ_223, подгруппа 5 — занятия ст.пр. Сидоровой в ауд. 3407. '
              '#СПТФ_251м — занятия ст.пр. Кудекиной в ауд. 3509, занятия ст.пр. Сидоровой в ауд. 3407.\n'
              '#РЛ_221 — занятия ст.пр. Кудекиной в ауд. 3509.')
        parsed=parse_post(post(text))
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['groups'],o['subgroup'],o['teachers'],o['rooms']) for o in parsed['operations']],[
            (['РЛ-222'],'подгруппа 4',['Сидоровой'],['3407']),
            (['РЛ-223'],'подгруппа 5',['Сидоровой'],['3407']),
            (['СПТФ-251М'],None,['Кудекиной'],['3509']),
            (['СПТФ-251М'],None,['Сидоровой'],['3407']),
            (['РЛ-221'],None,['Кудекиной'],['3509']),
        ])
        self.assertEqual([o['evidence']['line'] for o in parsed['operations']],[3,4,4,4,5])
        self.assertEqual([o['source_date'] for o in parsed['operations']],['2026-11-09']*5)

    def test_same_line_sections_with_semicolon_only_move_target_lesson(self):
        rows=[lesson('2026-12-11','20:10'),lesson('2026-12-09','18:40','Доц. П.Ф. Водолазов')]
        item=post('#ИОЗ_232 — занятие доц. Водолазова перенесено с VII пары 09.12 на VIII пару 10.12; '
                  '#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        report=parse_post(item)
        self.assertEqual([(o['groups'],o['source_date'],o['source_pairs'],o['destination_date'],o['destination_pairs'])
                          for o in report['operations']],[
            (['ИОЗ-232'],'2026-12-09',[7],'2026-12-10',[8]),
            (['ИОЗ-231'],'2026-12-11',[8],'2026-11-27',[7]),
        ])
        result,status=reconcile(rows,item)
        self.assertEqual(status['status'],'applicable',status)
        self.assertEqual(result[0]['date'],'2026-11-27')
        self.assertEqual(result[1],rows[1])

    def test_block_does_not_carry_room_or_teacher_to_next_operation(self):
        item=post('#ИОЗ_231 — доц. Нидерман: 01.12 VI пара, смена аудитории с 3205 на 3304; '
                  '#ИОЗ_232 — VIII пара 04.12 отменена.')
        a,b=parse_post(item)['operations']
        self.assertEqual(a['groups'],['ИОЗ-231'])
        self.assertEqual(a['teachers'],['Нидерман'])
        self.assertEqual(b['groups'],['ИОЗ-232'])
        self.assertEqual(b['teachers'],[])
        self.assertEqual(b['rooms'],[])
        self.assertIsNone(b['destination_date'])
        self.assertEqual(b['source_pairs'],[8])

    def test_literal_group_inside_quoted_subject_is_not_a_new_scope(self):
        item=post('#ИОЗ_231 — занятие доц. Нидерман по дисциплине «История; ИОЗ-232 — часть II» '
                  'пройдёт 27.11 на VII паре, ауд. 3407.')
        parsed=parse_post(item)
        one,=parsed['operations']
        self.assertEqual(one['groups'],['ИОЗ-231'])
        self.assertEqual(one['subject_evidence'],['История; ИОЗ-232 — часть II'])

    def test_prose_hashtag_does_not_own_following_continuation(self):
        item=post('#ИОЗ_232 — занятие доц. Водолазова перенесено с VII пары 09.12 на VIII пару 10.12.\n'
                  'Смотрите также #ИОЗ_231\n'
                  'занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        report=parse_post(item)
        self.assertEqual([op['groups'] for op in report['operations']],[['ИОЗ-232']])
        self.assertEqual(len(report['unparsed']),2)
        base=[lesson('2026-12-11','20:10')]
        result,outcome=reconcile(base,item)
        self.assertEqual(outcome['status'],'review')
        self.assertEqual(result,base)

    def test_second_header_replaces_only_the_shared_date(self):
        item=post('Изменение аудиторий на пятницу, 27 ноября:\n'
                  '#ИОЗ_231 — занятия доц. Нидерман в ауд. 3405.\n'
                  'Изменение аудиторий на вторник, 1 декабря:\n'
                  '#ИОЗ_232 — занятия доц. Водолазова в ауд. 3407.')
        a,b=parse_post(item)['operations']
        self.assertEqual((a['source_date'],b['source_date']),('2026-11-27','2026-12-01'))
        self.assertEqual((a['rooms'],b['rooms']),(['3405'],['3407']))
        self.assertIn('декабря',b['evidence']['shared_header'])
        self.assertNotIn('ноября',b['evidence']['shared_header'])

    def test_subgroup_continuation_never_applies_to_the_entire_group(self):
        item=post('Группа ИОЗ-231\nПодгруппа №2:\nVIII пара 11.12 отменена.\n'
                  'Группа ИОЗ-232: VII пара 27.11 отменена.')
        a,b=parse_post(item)['operations']
        self.assertEqual((a['groups'],a['subgroup']),(['ИОЗ-231'],'подгруппа 2'))
        self.assertEqual((b['groups'],b['subgroup']),(['ИОЗ-232'],None))
        base=[lesson('2026-12-11','20:10')]
        result,report=reconcile(base,item)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_explicit_independent_subgroup_cancellations_keep_dates(self):
        item=post('#ИОЗ_231 — для 1-й подгруппы 27.11 VII пара отменена, '
                  'а для 2-й подгруппы 04.12 VIII пара отменена.')
        ops=parse_post(item)['operations']
        self.assertEqual([(o['subgroup'],o['source_date'],o['source_pairs']) for o in ops],
                         [('подгруппа 1','2026-11-27',[7]),('подгруппа 2','2026-12-04',[8])])

    def test_conflicting_subgroup_labels_require_review(self):
        item=post('#ИОЗ_231, подгруппа 1 — 27.11 VII пара для 2-й подгруппы отменена.')
        result=parse_post(item)
        self.assertFalse(result['operations'])
        self.assertIn('разные подгруппы',result['unparsed'][0]['reason'])

    def test_new_shared_date_does_not_remove_safety_qualifiers(self):
        for prefix in ('Предварительно', 'Для подгруппы 2'):
            item=post(prefix+'\nИзменение аудиторий на пятницу, 27 ноября:\n'
                      '#ИОЗ_231 — занятия доц. Нидерман в ауд. 3407.')
            base=[lesson('2026-11-27','18:40')]
            result,report=reconcile(base,item)
            self.assertEqual(report['status'],'review',prefix)
            self.assertEqual(result,base)
