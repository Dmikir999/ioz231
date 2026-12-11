import unittest
from unittest.mock import patch
from scripts import qwen_v9_alignment as a
class AlignmentTest(unittest.TestCase):
    def test_equivalent_preposition(self):
        self.assertEqual(a.align('перенос со среды 18.03','с среды 18.03'),'со среды 18.03')
    def test_no_number_repair(self):
        with self.assertRaises(ValueError):a.align('ауд. 3403','ауд. 3404')
    def test_whitespace(self):
        self.assertEqual(a.align('III–IV  пары','III-IV пары'),'III–IV  пары')
    def test_ambiguous_normalized_match(self):
        with self.assertRaises(ValueError):a.align('АУД. 3403 / Ауд. 3403','ауд. 3403')
    def test_header(self):
        with patch.object(a.v9.old,'literal_inventory',return_value={'группы':['ИОЗ-231']}):
            self.assertEqual(a.unique_header({'text':'‼ ВНИМАНИЕ #ИОЗ_231 занятие перенесено'}),'#ИОЗ_231')
            self.assertIsNone(a.unique_header({'text':'‼ #ИОЗ_231 кроме студентов'}))
    def test_empty_not_evidence(self):
        with self.assertRaises(ValueError):a.align('text','')
