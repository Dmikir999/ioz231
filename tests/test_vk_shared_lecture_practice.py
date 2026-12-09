import json
from pathlib import Path
import unittest
from scripts.vk_language import parse_post

class SharedLecturePracticeTests(unittest.TestCase):
    def notice(self):
        return json.loads(Path(__file__).with_name('vk_shared_lecture_practice.json').read_text())

    def test_real_19782_common_lecture_and_each_practice_have_own_scope(self):
        result=parse_post(self.notice())
        self.assertFalse(result['unparsed'])
        self.assertEqual(len(result['operations']),4)
        lecture,*practice=result['operations']
        self.assertEqual(lecture['groups'],['ИОЗ-241','ИОЗ-242','ИЯЗ-241'])
        self.assertEqual((lecture['kind'],lecture['destination_pairs'],lecture['rooms']),('lecture',[2,3],[]))
        self.assertEqual([(o['groups'],o['destination_pairs'],o['rooms'],o['source_dates'],o['destination_dates']) for o in practice],
                         [(['ИОЗ-241'],[1],[],['2026-03-11'],['2026-03-28']),
                          (['ИОЗ-242'],[4],['3207'],['2026-03-11'],['2026-03-28']),
                          (['ИЯЗ-241'],[1,2],['3215'],['2026-03-28'],['2026-04-04'])])
        self.assertTrue(all(o['kind']=='practice' for o in practice))
        self.assertTrue(all(not o['source_pairs'] for o in result['operations']))

    def test_unknown_or_repeated_group_does_not_get_successful_matrix(self):
        for replacement in ['для группы ИОЗ-299','для группы ИОЗ-241']:
            item=self.notice();item['text']=item['text'].replace('для группы ИОЗ-242',replacement)
            result=parse_post(item)
            self.assertTrue(result['requires_review'])
            self.assertFalse(any(not o['text_issues'] for o in result['operations']))

    def test_date_contradiction_stays_visible(self):
        item=self.notice();item['text']=item['text'].replace('на субботу 04.04','на пятницу 04.04')
        result=parse_post(item)
        self.assertTrue(result['requires_review'])
        self.assertTrue(result['operations'][-1]['text_issues'])
