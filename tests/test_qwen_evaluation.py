import copy
import unittest
from scripts.qwen_evaluation import select, manifest, assess, digest
from scripts.qwen_excel_screen import screen
from scripts.vk_ai import FIELDS
from datetime import datetime
from zoneinfo import ZoneInfo

class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.p={'owner_id':-70091881,'id':12,'date':int(datetime(2026,12,10,tzinfo=ZoneInfo('Europe/Moscow')).timestamp()),
                'edited':0,'text':'#ИОЗ_231 — 11 декабря занятий у Иванова на V паре не будет.'}
        self.op={k:[] for k in FIELDS}
        self.op.update(type='cancel',groups=['ИОЗ-231'],teachers=['Иванова'],source_dates=['2026-12-11'],
                       source_pairs=[5],evidence=[self.p['text']],subgroup='',all_day=False)
        self.a={'operations':[self.op],'review':False}
    def test_duplicates_and_revisions(self):
        newer=dict(self.p,edited=self.p['date']+1,text='edited')
        self.assertEqual(select([self.p,self.p,newer]),[newer])
        self.assertEqual(select([self.p,newer],[(self.p['owner_id'],12)]),[])
        with self.assertRaises(ValueError): select([self.p,dict(self.p,text='collision')])
    def test_no_labels_no_accuracy(self):
        report=assess(manifest([self.p]),[])
        self.assertEqual(report['conservative_rate'],0)
        self.assertFalse(report['labels_complete'])
    def test_scoring_abstentions_and_revision(self):
        m=manifest([self.p])
        m['cases'][0]['label']={'classification':'actionable','operations':[self.op]}
        r={'owner_id':self.p['owner_id'],'id':12,'sha256':digest(self.p),'candidate':self.a}
        self.assertEqual(assess(m,[r])['conservative_rate'],1)
        self.assertEqual(assess(m,[dict(r,candidate=dict(self.a,review=True))])['conservative_rate'],0)
        self.assertEqual(assess(m,[])['conservative_rate'],0)
        with self.assertRaises(ValueError): assess(m,[dict(r,sha256='wrong')])
    def test_missing_group_refused(self):
        self.assertEqual(screen(self.p,self.a,{})['operations'][0]['status'],'review')
    def test_screen_never_mutates(self):
        snapshot={'group':'ИОЗ-231','pairs':{'5':['15:40','17:00']},
                  'entries':[{'id':'one','group':'ИОЗ-231','date':'2026-12-11','time':'15:40','teacher':'Доц. А.А. Иванов'}]}
        before=copy.deepcopy(snapshot)
        result=screen(self.p,self.a,{'ИОЗ-231':snapshot})
        self.assertEqual(result['status'],'shadow_only')
        self.assertEqual(snapshot,before)
        self.assertEqual(result['operations'][0]['status'],'source_exists')
        snapshot['entries'].append(dict(snapshot['entries'][0],id='two'))
        self.assertEqual(screen(self.p,self.a,{'ИОЗ-231':snapshot})['operations'][0]['status'],'review')
