import unittest
from unittest.mock import patch
from backend import j_data
from backend.j_engine import reason
from backend.j_check import union,score

class HybridTests(unittest.TestCase):
    def test_prompt_uses_real_words_and_phrases(self):
        r=dict(lex=['还没有','生僻','未'],wn=[],old='尚未',info=dict(sentence='尚未完成',old='尚未'),plain={'words':['还未']})
        blank=dict(r,lex=[],wn=[])
        def worker(module,x):
            self.assertEqual(module,'i_qwen')
            self.assertEqual(x['items'],[dict(r['info'],primary=['未'],phrases=['还没有'])])
            return [dict(sense='还没',words=['还没有'])]
        with patch.object(j_data,'memo',side_effect=lambda db,s,k,run:run()):
            j_data.guided(None,[dict(steps=[r,blank])],{'还','没有','未'},worker)
        self.assertEqual(blank['guided'],blank['plain'])
        self.assertEqual(r['guided']['words'],['还没有'])

    def test_merging_does_not_lose_origins(self):
        x=dict(lex=['只'],wn=['只','仅仅'],guided=dict(words=['只']))
        self.assertEqual(union(x,'guided'),{'只':['词典','词网','本地 4B'],'仅仅':['词网']})

    def test_wordnet_only_needs_mask_hit(self):
        from backend.j_engine import run_both
        empty=dict(words=[],sense='测试')
        x=dict(start=0,end=1,old='仅',pos='d',lex=[],wn=['只'],plain=empty,guided=empty,
               primary=['只'],phrases=[],key='x',checks={'只':[2,2]},extra=False)
        for pred,cos,expected in [(False,.99,[]),(True,.88,[]),(True,.9,['只'])]:
            result=[dict(candidates={'只':dict(predicted=pred,cos=cos)})]
            with patch('backend.j_engine.request',return_value=result),patch('backend.j_engine.freq',side_effect=lambda s:int(s=='只')),patch('backend.j_engine.run',return_value=[]) as rank:
                run_both([dict(source='仅限',news=True,steps=[x])],{'只'})
                for t in rank.call_args.args[0]:self.assertEqual(t['steps'][0]['words'],expected)

    def test_veto(self):
        for old,w,checks,pos in [('养蚕','养蜂',[1,-1],'v'),('科学馆','科技馆',[3,3],'n'),('停航','暂停',[2,3],'v')]:
            x=dict(old=old,extra=True,pos=pos,checks={w:checks},lex=[],wn=[])
            self.assertTrue(reason(x,w,{w},True))

    def test_reject_incomplete_verdicts(self):
        x=dict(start=0,end=1,lex=['只'],wn=[],plain=dict(words=[]),guided=dict(words=[]))
        for output in [[],[[1]],[[1,float('nan')]]]:
            with patch('backend.j_check.memo',side_effect=lambda db,s,k,run:run()),self.assertRaises(ValueError):
                score(None,[dict(source='仅',steps=[x])],lambda *args:output)
