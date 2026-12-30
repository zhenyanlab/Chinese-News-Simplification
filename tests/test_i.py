import unittest
from pathlib import Path
from backend.i_cache import targets,clean,MODEL
from backend.i_engine import guard

class LocalCandidates(unittest.TestCase):
    def test_only_local(self):
        self.assertEqual(MODEL,'Qwen3.5-4B')
        root=Path(__file__).resolve().parents[1]
        for f in ['run-i.ps1','backend/i_cache.py','backend/i_engine.py','backend/i_qwen.py','backend/publish_i.py']:
            code=(root/f).read_text(encoding='utf8').lower()
            for bad in ['deepseek','api_key','flash','client(','https://']:
                self.assertNotIn(bad,code)

    def test_locks_and_context(self):
        def plan(s,locked=False):
            return targets(dict(source=s,engine='news',tokens=[dict(word='尚未',start=0,end=2,inside=False,pos='d',locked=locked)],
                                steps=[dict(start=0,end=2,pos='d',choices=[dict(word='还没')])]))
        self.assertFalse(plan('尚未开放',True))
        self.assertNotEqual(plan('尚未开放')[0]['key'],plan('尚未决定')[0]['key'])
        self.assertNotIn('choices',plan('尚未决定')[0]['info'])

    def test_candidate_safety(self):
        def why(old,w,extra=False,sense='语义'):
            return guard(old+'安排。',dict(old=old,start=0,end=len(old),pos='v',sense=sense,extra=extra),w)
        self.assertTrue(why('养蚕','养蜂',True))
        self.assertTrue(why('晓','明',sense='清晨'))
        self.assertTrue(why('尚未','已经'))
        self.assertTrue(why('这一','那'))
        self.assertTrue(why('安装完毕','完工'))
        self.assertFalse(why('尚未','还没有'))

    def test_clean(self):
        x=dict(old='校方',sentence='校方宣布')
        self.assertEqual(clean(x,dict(sense='学校',words=['校方','学校','学校','校方宣布']))['words'],['学校'])
        for words in [None,['学校']*6,['学校！'],['校方宣布'],[1]]:
            with self.assertRaises(ValueError):clean(x,dict(sense='学校',words=words))
