import unittest
from datetime import date
from unittest.mock import patch
from scripts.xlsx_groups import extract_group, group_cell, locate_group

PERIODS=[(date(2026,12,1),date(2026,12,30))]
ROWS={7:{'C':'ИОЗ-231','D':'ИОЗ-232','E':'ИЯЗ-231'},8:{'A':'Пн','B':'V 15:40-17:00','C':'История (лк.) 07.12','D':'Философия (пр.) 07.12','E':'Язык (пр.) 07.12'},9:{'B':'VI 17:10-18:30','C':'Общество (лк.) 07.12'},10:{'A':'Вт','B':'V 15:40-17:00','C':'История (лк.) 08.12'},11:{'B':'VI 17:10-18:30','C':'Общество (лк.) 08.12'}}
class GroupExcelTests(unittest.TestCase):
    def test_shared_electives_require_matching_row_date_kind_and_group(self):
        city='КВ Образовательное пространство столичного мегаполиса'
        project='КВ Организация проектной деятельности обучающихся при изучении обществознания'
        def extract(peer, header='ИОЗ-231'):
            rows={**ROWS,7:{**ROWS[7],'C':header},8:{**ROWS[8],'C':peer,'D':project+' (лк.) 07.12'}}
            with patch('scripts.xlsx_groups.locate_group',return_value=('4иоз',7,'D',rows,set())):
                return extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)[0]
        both=extract(city+' (лк.) 07.12, 14.12')
        self.assertEqual([e['subject'] for e in both],[city,project])
        self.assertEqual({e['group'] for e in both},{'ИОЗ-232'})
        self.assertEqual({e['parallel_id'] for e in both},{both[0]['id']})
        self.assertNotEqual(both[0]['id'],both[1]['id'])
        for single in (extract(city+' (пр.) 07.12'),extract(city+' (лк.) 14.12'),
                       extract(city+' (лк.) 07.12','ИОЗ-233'),extract('История (лк.) 07.12')):
            self.assertEqual([e['subject'] for e in single],[project])
            self.assertNotIn('parallel_id',single[0])

    def test_exact_group_column(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4иоз','4ияз']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            entries,ctx,sheet=extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)
            self.assertEqual([e['subject'] for e in entries],['Философия'])
            self.assertEqual(ctx.slots[5],'15:40')
            entries,ctx,_=extract_group(b'x','ИЯЗ-231',PERIODS,minimum=1)
            self.assertEqual([e['subject'] for e in entries],['Язык'])
    def test_repeated_headers_are_not_lessons(self):
        rows={**ROWS,12:{'D':'УЧЕБНЫЕ ГРУППЫ'},13:{'D':'ИОЗ-232'}}
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4иоз']),patch('scripts.xlsx_groups._sheet_rows',return_value=rows):
            entries,_,_=extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)
            self.assertEqual(len(entries),1)
    def test_approval_footer_is_not_a_lesson(self):
        rows={**ROWS,12:{'D':'_____________ директор ИГН В.В. Кириллов'}}
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4иоз']),patch('scripts.xlsx_groups._sheet_rows',return_value=rows):
            self.assertEqual(len(extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)[0]),1)
        rows={**ROWS,9:{**ROWS[9],'D':'_____________ директор ИГН В.В. Кириллов'}}
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4иоз']),patch('scripts.xlsx_groups._sheet_rows',return_value=rows):
            with self.assertRaises(ValueError):extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)
    def test_unlabelled_known_pair_intervals(self):
        rows={n:{**row, 'B':row['B'].split(' ',1)[1]} if 'B' in row else row for n,row in ROWS.items()}
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4ияз']),patch('scripts.xlsx_groups._sheet_rows',return_value=rows):
            _,context,_=extract_group(b'x','ИЯЗ-231',PERIODS,minimum=1)
            self.assertEqual(context.slots,{5:'15:40',6:'17:10'})
    def test_group_specific_fourth_pair(self):
        for group,sheet,interval,col in [('ИОЗ-232','4иоз','14:20-15:30','D'),('ИЯЗ-231','4ияз','14:10-15:30','E')]:
            rows={**ROWS,12:{'A':'Ср','B':interval,col:'История (лк.) 09.12'}}
            with patch('scripts.xlsx_groups.sheet_names',return_value=[sheet]),patch('scripts.xlsx_groups._sheet_rows',return_value=rows):
                entries,context,_=extract_group(b'x',group,PERIODS,minimum=1)
                self.assertEqual(context.pairs[4],tuple(interval.split('-')))
                self.assertTrue(any(e['time']==interval.split('-')[0] for e in entries))
    def test_only_explicit_merge(self):
        self.assertEqual(group_cell(ROWS,set(),9,'D'),'')
        self.assertEqual(group_cell(ROWS,{'C9:D9'},9,'D'),ROWS[9]['C'])
    def test_duplicate_header_fails(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['a','b']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            with self.assertRaises(ValueError):locate_group(b'x','ИОЗ-232')
    def test_canonical_teaching_sheet_wins_over_exam_sheet(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['Экзамены','4иоз','4ияз']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            self.assertEqual(locate_group(b'x','ИОЗ-232')[:3],('4иоз',7,'D'))
            self.assertEqual(locate_group(b'x','ИЯЗ-231')[:3],('4ияз',7,'E'))
    def test_unknown_sheet_never_selected(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['Экзамены']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            with self.assertRaises(ValueError):locate_group(b'x','ИЯЗ-231')
    def test_group_note_uses_full_name(self):
        from scripts.xlsx_reader import _expand_segment
        warnings=[]
        self.assertEqual(_expand_segment('История (лк.) 07.12 для группы ИОЗ-231',0,'15:40','17:00',8,warnings,PERIODS,'ИЯЗ-231'),[])
