import json,unittest
from scripts.qwen_segmented import partition,infer
class SegmentationTests(unittest.TestCase):
    def setUp(self):
        self.text='‼ ВНИМАНИЕ ‼ #РЛ_204, #РЛ_205\nГруппа РЛ-204\n10.05 назначено занятие доц. Пыхтиной на III паре (вместо 26.05)\nГруппа РЛ-205\n26.04 назначено занятие доц. Пыхтиной на III паре (вместо 02.06)'
        self.post={'id':1,'date':1679386410,'text':self.text}
    def test_exact_conservation(self):
        p=partition(self.text);self.assertIsNotNone(p)
        self.assertEqual(len(p['sections']),2)
        self.assertEqual(p['preamble']+''.join(x['text'] for x in p['sections']),self.text)
        self.assertNotIn('РЛ-205',p['sections'][0]['text'])
    def test_inline_headers(self):
        p=partition(self.text.replace('\n',' '))
        self.assertIsNotNone(p)
        self.assertEqual(len(p['sections']),2)
    def test_unsafe_scope(self):
        for s in (self.text+' соответственно',self.text.replace('‼ ВНИМАНИЕ ‼','Все занятия завтра'),self.text+' #ИОЗ_231',self.text+'\\nДля всех аудитория 3405'):
            self.assertIsNone(partition(s))
    def test_aggregate(self):
        seen=[]
        def generate(p,lib):
            seen.append(p['text'])
            return {'reply':json.dumps({'статус':'изменение','операции':[{'тип':'перенос','группы':['РЛ-204' if 'РЛ-204' in p['text'] else 'РЛ-205']}]}),'finish_reason':'stop'}
        r=infer(self.post,[],generate=generate)
        self.assertTrue(r['segmented']);self.assertEqual(len(seen),2)
        self.assertEqual(len(json.loads(r['reply'])['операции']),2)
    def test_segment_failure_is_not_empty_success(self):
        r=infer(self.post,[],generate=lambda p,l:{'reply':'','finish_reason':'length'})
        self.assertEqual(r['finish_reason'],'segment_failure')
    def test_mixed_unresolved(self):
        def generate(p,l):
            a={'статус':'изменение','операции':[{'тип':'перенос'}]} if 'РЛ-204' in p['text'] else {'статус':'неуточненное изменение','операции':[]}
            return {'reply':json.dumps(a),'finish_reason':'stop'}
        self.assertEqual(infer(self.post,[],generate=generate)['finish_reason'],'mixed_unresolved')
    def test_unsplit(self):
        p=dict(self.post,text='Завтра занятий не будет.')
        r=infer(p,[],generate=lambda p,l:{'reply':'{}','finish_reason':'stop'})
        self.assertFalse(r['segmented'])
