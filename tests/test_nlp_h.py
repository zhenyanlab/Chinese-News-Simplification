import unittest
from backend.nlp_h import choose,syntax,simple
from backend.publish_h import verify_trace,generate

def stub(src):
    tok=dict(word=src,pos='n',head=0,rel='HED',locked=False,start=0,end=len(src),inside=True)
    lexical,result,rule=syntax(src,[tok],[])
    return dict(tokens=[tok],steps=[],source=src,lexical=lexical,output=result,rule=rule)

class HTests(unittest.TestCase):
    def test_replay(self):
        t=stub('满面尘灰')
        verify_trace(t['source'],t)
        for field in ('output','source','lexical','rule'):
            with self.assertRaises(ValueError):verify_trace(t['source'],dict(t,**{field:'错位'}))
    def test_candidate_guard(self):
        s=dict(freq=3,inside=False,choices=[dict(word='甲',cos=.49,simple=True,freq=6),dict(word='乙',cos=.89,simple=True,freq=4)])
        choose(s)
        self.assertEqual(s['chosen'],'乙')
        self.assertIn('reject',s['choices'][0])
    def test_simple(self):
        self.assertTrue(simple('一直下雨',{'一直','下雨'}))
        self.assertFalse(simple('一直下雨',{'一直','下'}))
    def test_no_result_or_bad_alignment(self):
        with self.assertRaises(ValueError):generate(['一'],{},lambda a,b:[])
        with self.assertRaises(ValueError):generate(['一'],{},lambda a,b:[stub('二')])
        with self.assertRaises(ValueError):generate([''],{})
    def test_no_low_score_rewrite(self):
        t=stub('何时')
        t['steps']=[dict(start=0,end=2,old='何时',chosen='何地',choices=[dict(word='何地',cos=.3)])]
        with self.assertRaises(ValueError):verify_trace('何时',t)

if __name__=='__main__':unittest.main()
