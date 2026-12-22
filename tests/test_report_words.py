"""逐句报告的分词、打分和黄色标记须共用词边界。"""
import unittest
from backend.primary_lex import OUT
from backend.report_metrics import analyse,measure

class WordBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        words=(OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines()
        cls.lib=dict.fromkeys(words,(1,))

    def words(self,text):
        return [w for w,_ in measure(text,self.lib)['terms']]

    def test_f13(self):
        text='床前，有一片很亮的月光照下来。'
        self.assertEqual(self.words(text),'床 前 有 一 片 很 亮 的 月光 照 下来'.split())
        parts,m=analyse('F',text,'床前明月光，',self.lib)
        self.assertEqual(parts,[[text,False]])
        self.assertEqual((m['inside'],m['total'],m['coverage'],m['outside'],m['difference']),(11,11,100,0,69.2))

    def test_same_boundary_for_others(self):
        self.assertEqual(self.words('床前有一片明亮的月光。'),'床 前 有 一 片 明亮 的 月光'.split())
        self.assertEqual(self.words('一层，两位，十个，一尺，一车，一丈。'),'一 层 两 位 十 个 一 尺 一 车 一 丈'.split())
        self.assertEqual(self.words('阳光照下来，月光照在床前。'),'阳光 照 下来 月光 照 在 床 前'.split())

    def test_no_indiscriminate_splitting(self):
        self.assertEqual(self.words('一定，一起，一切，光照，月光照射，充电桩。'),'一定 一起 一切 光照 月光 照射 充电桩'.split())
        self.assertIn('光照',self.words('这个月光照充足。'))
        self.assertIn('光照',self.words('植物需要光照。'))
        self.assertIn('运营',self.words('恢复运营。'))

    def test_productive_and_split_marks(self):
        self.assertEqual(self.words('今天上午，每天，低下头。'),'今天 上午 每 天 低下 头'.split())
        for text in ('[充电]桩','[科学]馆','充[电]桩'):
            parts,m=analyse('E',text,text,self.lib)
            self.assertEqual(m['total']-m['inside'],1)
            self.assertEqual(''.join(w for w,f in parts),text)
            self.assertFalse(any(f and ('[' in w or ']' in w) for w,f in parts))
    def test_marks_and_unscored_source(self):
        text='[月光]照在一片[充电桩]上。'
        parts,m=analyse('F',text,'',self.lib)
        self.assertEqual([w for w,f in parts if f],['充电桩'])
        self.assertEqual(''.join(w for w,f in parts),text)
        self.assertEqual(m['inside'],m['total']-1)
        self.assertEqual(analyse('A',text,text,self.lib),(parts,None))
        with self.assertRaises(ValueError):measure('123！',self.lib)
