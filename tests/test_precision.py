import unittest
from backend.precision import evaluate,card,CASES
from backend.report_metrics import norm

class Precision(unittest.TestCase):
    def score(self,i,y):
        a,n=CASES[i-1]
        return evaluate(i,a[n],dict(parts=[[y,False]],review=dict(total=90,vocab=75,faith=4,failed=False,natural=4,brief=4)),{})
    def test_anchor(self):
        for i,(a,n) in enumerate(CASES,1):
            self.assertTrue(all(w in norm(a[n]) for w in card(i)[1]))
            self.assertFalse(self.score(i,a[n])['hits'])
    def test_fact(self):
        for i,y in [(9,'穿黄衣服的人，穿白衣服的人。'),(10,'把车推回去。'),(20,'施工方说月底前会装完。'),(21,'寒假期间科学馆每周三免费开放。'),(29,'渡船每天上午停靠东岛。')]:
            self.assertIsNone(self.score(i,y)['total'])
    def test_length(self):
        r=self.score(25,'学校还没决定要不要取消周五的运动会。')
        self.assertEqual(len(r['hits']),3)
        self.assertEqual(r['total'],self.score(25,'学校还没决定要不要取消周五的运动会。学校还没决定。')['total'])
        self.assertLess(self.score(25,'校方尚未决定是否取消周五的运动会。')['total'],r['total'])
