import unittest
from datetime import date
from unittest.mock import patch
from scripts.xlsx_groups import extract_group, group_cell, locate_group

PERIODS=[(date(2026,12,1),date(2026,12,30))]
ROWS={7:{'C':'ИОЗ-231','D':'ИОЗ-232','E':'ИЯЗ-231'},8:{'A':'Пн','B':'V 15:40-17:00','C':'История (лк.) 07.12','D':'Философия (пр.) 07.12','E':'Язык (пр.) 07.12'},9:{'B':'VI 17:10-18:30','C':'Общество (лк.) 07.12'},10:{'A':'Вт','B':'V 15:40-17:00','C':'История (лк.) 08.12'},11:{'B':'VI 17:10-18:30','C':'Общество (лк.) 08.12'}}
class GroupExcelTests(unittest.TestCase):
    def test_exact_group_column(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['4иоз']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            entries,ctx,sheet=extract_group(b'x','ИОЗ-232',PERIODS,minimum=1)
            self.assertEqual([e['subject'] for e in entries],['Философия'])
            self.assertEqual(ctx.slots[5],'15:40')
            entries,ctx,_=extract_group(b'x','ИЯЗ-231',PERIODS,minimum=1)
            self.assertEqual([e['subject'] for e in entries],['Язык'])
    def test_only_explicit_merge(self):
        self.assertEqual(group_cell(ROWS,set(),9,'D'),'')
        self.assertEqual(group_cell(ROWS,{'C9:D9'},9,'D'),ROWS[9]['C'])
    def test_duplicate_header_fails(self):
        with patch('scripts.xlsx_groups.sheet_names',return_value=['a','b']),patch('scripts.xlsx_groups._sheet_rows',return_value=ROWS):
            with self.assertRaises(ValueError):locate_group(b'x','ИОЗ-232')
    def test_group_note_uses_full_name(self):
        from scripts.xlsx_reader import _expand_segment
        warnings=[]
        self.assertEqual(_expand_segment('История (лк.) 07.12 для группы ИОЗ-231',0,'15:40','17:00',8,warnings,PERIODS,'ИЯЗ-231'),[])
