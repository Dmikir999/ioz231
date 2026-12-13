import unittest
from scripts.source_probe import fingerprint


class SourceProbeTest(unittest.TestCase):
    def test_edit_delete_attachment_and_workbook(self):
        item = dict(id=1, date=2, text='Текст')
        file = dict(hash='hash', size=5, mtime=1)
        def digest(post, count=2, excel=file):
            return fingerprint(dict(count=count, items=[post]), excel)
        original = digest(item)
        self.assertEqual(original, digest(dict(item, likes=3)))
        for p in [dict(edited=2), dict(text='Новое'), dict(attachments=[dict(type='photo', photo=dict(id=5))])]:
            self.assertNotEqual(original, digest(dict(item, **p)))
        self.assertNotEqual(original, digest(item, 1))
        self.assertNotEqual(original, digest(item, excel=dict(file, hash='new')))
        with self.assertRaises(ValueError):
            fingerprint(dict(items=[]), file)
