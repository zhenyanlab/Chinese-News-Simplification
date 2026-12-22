import unittest
from backend.grpo_reward import reward,score,hard_error
from backend.primary_lex import OUT

class Rewards(unittest.TestCase):
    def setUp(self):
        self.lib=dict.fromkeys((OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines(),(1,))
        self.x=dict(original='学生可在3天内登记。',chosen='学生可以在3天内登记。',lines=['学生可在3天内登记。'],sentence=1)
    def test_guard(self):
        for bad in ('','3','学生要在4天内登记。','[小明]去登记，限3天。','改写：3天。'):
            self.assertTrue(hard_error(self.x,bad))
        good=self.x['chosen']
        a=reward(self.x,good,dict(faith=4,read=4),self.lib)
        b=reward(self.x,good+'这是一个很好的事情。',dict(faith=4,read=4),self.lib)
        self.assertGreater(a,b)
        self.assertLess(reward(self.x,'学生不可以在3天内登记。',dict(faith=1,read=4),self.lib),0)
    def test_deduplicate(self):
        def ask(stage,batch):
            self.assertEqual(len(batch['样本']),1)
            return dict(rows=[dict(id=1,faith=4,read=3)])
        values=score([(self.x,self.x['chosen'])]*3+[(self.x,'')],ask,self.lib)
        self.assertEqual(values[0],values[2])
        self.assertLess(values[3][0],0)
