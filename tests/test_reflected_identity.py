import unittest
from scripts.vk_reconcile import verify_reflected_transfer

class ReflectedIdentityTests(unittest.TestCase):
    def test_attribution(self):
        row=dict(id='new',group='ИОЗ-231',teacher='Иванов',subject='История',kind='Лекция',date='2026-12-10',time='18:40')
        url='https://vk.com/wall-70091881_1'
        prior=dict(row,id='old',changed=True,change_url=url,previous_date='2026-12-01',previous_time='20:10')
        def verify(history):
            return verify_reflected_transfer([row],{},'2026-12-01','2026-12-10',['20:10'],['18:40'],url,[],history)
        self.assertTrue(verify([prior]))
        self.assertFalse(verify([]))
        self.assertFalse(verify([prior,dict(prior,id='other')]))
        for change in (dict(subject='Право'),dict(change_url='other'),dict(previous_time='17:00'),dict(cancelled=True),dict(parallel_id='p')):
            self.assertFalse(verify([dict(prior,**change)]))
