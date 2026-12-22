"""模拟窄词库导入，覆盖污染和无效标注拒绝。"""
import unittest
from copy import deepcopy
from backend.focus import parse_doc,validate
from backend.grpo_run import training_job
from backend.process_format import sha

class Focus(unittest.TestCase):
    def setUp(self):
        self.lines=[f'| {i} | 模拟 | 第{i}组前往公园。 | 第{i}组去公园。 | 前往 → 去 |' for i in range(1,101)]
        self.rows=parse_doc(self.lines)
        self.lib={'去':(1,)}

    def test_pair_context(self):
        validate(self.rows,[],self.lib)
        self.assertEqual(self.rows[0]['lines'],self.rows[1]['lines'])
        self.assertEqual(len({x['doc'] for x in self.rows}),50)
        self.assertEqual([r['sentence'] for r in self.rows[:4]],[1,2,1,2])

    def test_bad_import(self):
        for rows in [self.lines[:-1],self.lines[::-1],[self.lines[0],self.lines[1].replace('模拟','其他')]+self.lines[2:]]:
            with self.assertRaises(ValueError):parse_doc(rows)

    def test_contamination(self):
        for change in [dict(targets=[]),dict(targets=[['前往','来']]),dict(chosen='第5组去公园。'),
                       dict(lines=[]),dict(sentence=2),dict(chosen='第1组去公园3次。')]:
            rows=deepcopy(self.rows)
            rows[0].update(change)
            with self.assertRaises(ValueError):validate(rows,[],self.lib)
        with self.assertRaises(ValueError):validate(self.rows,self.rows[:1],self.lib)

    def test_separate_data(self):
        cfg=dict(models=dict(sft=dict(data_sha='parent')),test_prompt_sha='t')
        old,a=training_job(cfg,self.rows,102)
        new,b=training_job(cfg,self.rows,103)
        self.assertNotEqual(a,b)
        self.assertEqual(old['parent'],new['parent'])
        self.assertEqual(new['training_sha'],sha(self.rows))
        self.assertNotIn('training_sha',old)
