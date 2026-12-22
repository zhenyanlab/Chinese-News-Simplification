import unittest,csv
from backend.primary_lex import OUT,decode
from backend.primary_trial import guide,levels

class Primary(unittest.TestCase):
    def test_file_integrity(self):
        items=(OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines()
        with (OUT/'primary-1-6.tsv').open(encoding='utf-8-sig') as f:table=list(csv.DictReader(f,delimiter='\t'))
        self.assertEqual(len(set(items)),11677)
        self.assertEqual(items,[row['词语'] for row in table])
        self.assertTrue(all(row['最早级别'] in ('1','2','3') for row in table))
        self.assertEqual(sum('4' in row['电子版所列全部级别'] for row in table),111)
        self.assertIn('完毕',items)
        self.assertNotIn('尚未',items)
        self.assertNotIn('施工方',items)
    def test_bad_import(self):
        with self.assertRaises(ValueError):decode(b'partial data')
    def test_word_boundaries(self):
        lib={'运营':[4],'恢复':[2],'开放':[1,3]}
        self.assertEqual(levels('恢复[运营]。',lib),[('恢复',2),('运营',4)])
        self.assertEqual(levels('开放',lib),[('开放',1)])
        self.assertTrue(all(n==0 for _,n in levels('施工方',lib)))
    def test_scope(self):
        lib={'运营':[4]}
        self.assertEqual(guide('恢复运营',lib,0),'')
        self.assertNotIn('开船',guide('恢复运营',lib,2,'地铁线路'))
        self.assertIn('开船',guide('恢复运营',lib,2,'轮渡停航'))
        self.assertNotIn('语境',guide('恢复运营',lib,2,'轮渡停航'))
        self.assertNotIn('语境',guide('施工方将安装充电桩',lib,2))
        self.assertNotIn('负责安装',guide('施工方负责维修',lib,2))
