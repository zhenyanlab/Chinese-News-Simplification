import unittest
from backend.primary_lex import OUT
from backend.replace_reward import replacements,extra,augmented,validate,BONUS

class Replacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=dict.fromkeys((OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines(),(1,))
        cls.x=dict(original='学生尚未离场。',chosen='学生还没有离开。',lines=['学生尚未离场。'],sentence=1)
        cls.v=dict(faith=4,read=4)

    def mapping(self,*pairs):
        return {'ok':True,'swaps':[{'from':a,'to':b} for a,b in pairs]}

    def test_positive(self):
        m=self.mapping(('尚未','还没有'),('离场','离开'),('离场','离开'))
        checked,bonus=extra(self.x,self.x['chosen'],self.v,m,self.lib)
        self.assertEqual(checked,[['尚未','还没有'],['离场','离开']])
        self.assertEqual(bonus,BONUS)
        self.assertEqual(extra(self.x,self.x['chosen'],self.v,self.mapping(('尚未','还没有')),self.lib)[1],BONUS/2)

    def test_ignore(self):
        m=self.mapping(('尚未','还没有'),('离场','离开'))
        for text in ['学生尚未离场。','学生尚未离场。还没有离开。','学生。','学生还没有离开3天。','学生[小李]还没有离开。']:
            self.assertEqual(replacements(self.x,text,m,self.lib),[])
        for v in [dict(faith=2,read=4),dict(faith=4,read=2)]:
            self.assertEqual(extra(self.x,self.x['chosen'],v,m,self.lib),([],0))
        self.assertEqual(extra(self.x,self.x['chosen'],self.v,dict(m,ok=False),self.lib),([],0))
        p=dict(self.x,original='[离场]。',chosen='[离场]。')
        self.assertEqual(replacements(p,'离开。',m,self.lib),[])

    def test_fragment_or_overlap(self):
        bad=self.mapping(('尚未','还没'),('离场','学生'),('离场','离'),('学生','离开'),('离场','远方'))
        self.assertEqual(replacements(self.x,self.x['chosen'],bad,self.lib),[])
        same=self.mapping(('尚未','还没有'),('离场','没有'))
        self.assertEqual(len(replacements(self.x,self.x['chosen'],same,self.lib)),1)
        for invalid in [{},{'ok':1,'swaps':[]},{'ok':True,'swaps':[{}]}]:
            with self.assertRaises(ValueError):validate(invalid)

    def test_review(self):
        from backend.lex_audit import checked_pairs
        pairs=[['尚未','还没有'],['离场','离开']]
        checked_pairs(self.x,self.x['chosen'],pairs,self.lib)
        for invalid in (pairs*2,[['离场','离']],[['学生','离开']],[['尚未','已经']],['错位']):
            with self.assertRaises(ValueError):checked_pairs(self.x,self.x['chosen'],invalid,self.lib)

    def test_group(self):
        def ask(stage,batch):
            return dict(rows=[dict(id=t['id'],faith=4,read=4,**self.mapping(('尚未','还没有'),('离场','离开'))) for t in batch['样本']])
        scores=augmented([(self.x,y) for y in [self.x['chosen'],self.x['original'],self.x['chosen'],'']],ask,self.lib)
        self.assertEqual(scores[0],scores[2])
        self.assertGreater(scores[0][0],scores[1][0])
        self.assertEqual(scores[-1][0],-1.)
        self.assertEqual(scores[1][1]['bonus'],0)
