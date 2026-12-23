import unittest
from backend.calibration import SYSTEM,calibrated,summary,accept,calibrated_prompt
from backend.semantic_pairs import validate,examples,HOLDOUT,CALIBRATION
from backend.grpo_run import training_job
from backend.grpo_reward import reward
from backend.replace_reward import extra

class Calibration(unittest.TestCase):
    def test_isolation(self):
        dev,test=validate([])
        self.assertEqual((len(dev),len(test)),(12,24))
        prompt=calibrated_prompt()
        for x in dev:
            self.assertIn(x['original'],prompt)
            self.assertIn(x['bad'],prompt)
        for x in test:
            for k in ('original','good','bad','chosen'):
                self.assertNotIn(x[k],prompt)
        with self.assertRaises(ValueError):validate([test[1]])

    def test_route(self):
        ask=calibrated(lambda stage,data:(stage,data))
        self.assertEqual(ask('grpo',{}),('grpo_semantic',{}))
        for stage in ('faith','lex_align','fluency'):
            self.assertEqual(ask(stage,{}),(stage,{}))
        self.assertNotEqual(SYSTEM['grpo'],SYSTEM['grpo_semantic'])
        cfg=dict(models=dict(sft={}),test_prompt_sha='abc')
        a,first=training_job(cfg,[],103)
        b,second=training_job(cfg,[],104)
        self.assertNotEqual(first,second)
        for k in ('pairs','signature','parent','training_sha'):self.assertEqual(a[k],b[k])

    def test_veto(self):
        x=examples(CALIBRATION)[0]
        j=dict(faith=2,read=4)
        self.assertLess(reward(x,x['bad'],j,{}),0)
        self.assertEqual(extra(x,x['bad'],j,dict(ok=True,swaps=[]),{}),([],0))

    def test_threshold_vs_rank(self):
        ok=(.8,dict(faith=4))
        err=(-.8,dict(faith=2))
        miss=(.5,dict(faith=3))
        stats=summary([ok,miss,ok,err])
        self.assertEqual(stats,dict(correct=1,missed=1,pairs=2,rejected=0,ranked=2))
        full=summary([ok,err]*24)
        self.assertTrue(accept(full,full))
        self.assertFalse(accept(full,dict(full,missed=1)))
        self.assertFalse(accept(full,dict(full,rejected=1)))
        self.assertFalse(accept(full,stats))
        for incomplete in ([],[ok],[ok,(-1,{})]):
            with self.assertRaises(ValueError):summary(incomplete)
