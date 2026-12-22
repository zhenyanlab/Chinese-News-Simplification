"""对实际版本导出做只读回归，并在副本上注入错误。"""
import json,unittest,copy
from backend.cycle_data import ROOT,verify,norm
from backend.core import validate
from backend.process_format import sha

def release():
    return [json.loads(s) for part in ['valid','train'] for s in (ROOT/'output'/f'cycle-v2-{part}.jsonl').read_text(encoding='utf8').splitlines()]

class Cycle(unittest.TestCase):
    def setUp(self):self.data=release()
    def test_frozen(self):
        verify(self.data)
        self.assertEqual(sha(self.data[20:]),'f6e79d489a1df2f15d97cebbf7a4c81aeb52a161ca7ed6dfc0a140a4db6e2e15')
        self.assertEqual(sha(self.data[:20]),'e34a03b5fcf4f5890f3b55c9bc6dbf08b939dea21807f3517384e6f3eaf2a3a4')
    def test_rows(self):
        for x in self.data:
            self.assertFalse(validate(x['original'],x['answer'],[]))
            if x['category'] in ('新闻','时事'):
                self.assertTrue(400<=len(''.join(x['lines']))<=500)
                self.assertEqual(x['category']=='时事',x['source'].startswith('https://'))
    def test_count(self):
        with self.assertRaises(ValueError):verify(self.data[:-1])
    def test_duplicate(self):
        self.data[35]['answer']=self.data[21]['answer']
        with self.assertRaisesRegex(ValueError,'重复'):verify(self.data)
    def test_context_leak(self):
        self.data[21]['lines'].append(self.data[1]['original'])
        with self.assertRaisesRegex(ValueError,'泄漏'):verify(self.data)
    def test_misalignment(self):
        self.data[43]['original']='不属于本篇的句子。'
        with self.assertRaisesRegex(ValueError,'配对'):verify(self.data)
    def test_wrong_batch(self):
        self.data[119]['round']=2
        with self.assertRaisesRegex(ValueError,'批次'):verify(self.data)
