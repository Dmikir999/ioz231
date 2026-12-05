from datetime import date
from io import BytesIO
from unittest import TestCase
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.xlsx_reader import NS, PKG_NS, parse_xlsx


def workbook():
    # One merged practice split by explicit group notes, one empty D cell,
    # then two independent cells. Use inline formatting runs for the shared row.
    sheet = ET.Element('worksheet', xmlns=NS['x'])
    data = ET.SubElement(sheet, 'sheetData')
    shared = ['История (пр.) 09.11 для группы ИОЗ-231 Доц. А.Ю. Челнокова Ауд. 3509',
              ' / Логика (пр.) 09.11 для группы ИОЗ-232 Проф. С.В. Черненькая Ауд. 3506']
    rows = {
        7: {'C': 'ИОЗ-231', 'D': 'ИОЗ-232'},
        8: {'A': 'Пн.', 'B': '18.40 - 20.00', 'C': shared},
        9: {'B': '17.10 - 18.30', 'C': 'Культура (лк.) 09.11 Доц. А.Ю. Челнокова Ауд. 3207'},
        10: {'B': '20.10 - 21.30', 'C': shared[1][3:].replace(' для группы ИОЗ-232', ''),
             'D': shared[0].replace(' для группы ИОЗ-231', '')},
    }
    for n, cells in rows.items():
        row = ET.SubElement(data, 'row', r=str(n))
        for column, value in cells.items():
            inline = ET.SubElement(ET.SubElement(row, 'c', r=f'{column}{n}', t='inlineStr'), 'is')
            if isinstance(value, list):
                for part in value:
                    ET.SubElement(ET.SubElement(inline, 'r'), 't').text = part
            else:
                ET.SubElement(inline, 't').text = value
    ET.SubElement(ET.SubElement(sheet, 'mergeCells'), 'mergeCell', ref='C8:D8')
    buf = BytesIO()
    with ZipFile(buf, 'w') as archive:
        archive.writestr('xl/workbook.xml', f'<workbook xmlns="{NS["x"]}" xmlns:r="{NS["r"]}"><sheets>'
                         '<sheet name="4иоз" r:id="rId1"/></sheets></workbook>')
        archive.writestr('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{PKG_NS["p"]}">'
                         '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr('xl/worksheets/sheet1.xml', ET.tostring(sheet, encoding='utf-8'))
    return buf.getvalue()


class PeerWorkbookTests(TestCase):
    def test_only_a_declared_merge_shares_content_and_notes_select_the_group(self):
        peer = []
        blob = workbook()
        args = (blob, '4иоз', [(date(2026, 11, 1), date(2026, 11, 30))], {'minimum_lessons': 1})
        ours, warnings = parse_xlsx(*args, neighbor_entries=peer)
        self.assertFalse(warnings)
        self.assertEqual(parse_xlsx(*args), (ours, warnings))
        self.assertEqual([(r['group'], r['time'], r['subject']) for r in ours], [
            ('ИОЗ-231', '17:10', 'Культура'), ('ИОЗ-231', '18:40', 'История'), ('ИОЗ-231', '20:10', 'Логика')])
        self.assertEqual([(r['group'], r['time'], r['subject']) for r in peer], [
            ('ИОЗ-232', '18:40', 'Логика'), ('ИОЗ-232', '20:10', 'История')])
