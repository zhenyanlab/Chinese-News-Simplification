import unittest
from backend.process_format import parse,target,prompt,folder,INSTRUCTION,check_adapter

class TestProcess(unittest.TestCase):
    def test_answer(self):
        y='学校还没有通知大家。'
        self.assertEqual(parse(target(y)),(y,'','仅改写'))
        self.assertEqual(target(y),y)
        self.assertNotIn('改写：',INSTRUCTION)
        self.assertIn('只输出改写后的正文',INSTRUCTION)
    def test_old_marker(self):
        text='卖炭翁，在南山里砍柴烧炭。'
        for raw in [text+'\n\n改写：',text+'  改写:',text+'改写：','改写：'+text,'改写: '+text]:
            self.assertEqual(parse(raw),(text,'','仅改写'))
            with self.assertRaises(ValueError):target(raw)
        literal='老师说：“改写：只改第一句。”'
        self.assertEqual(parse(literal)[0],literal)
    def test_bad_adapter(self):
        with self.assertRaises(ValueError):
            check_adapter(dict(model='Qwen3.5-4B',experiment=dict(mode='answer',prompt_sha='wrong')))
    def test_workbench_plain(self):
        from backend.local_model import add_comparison
        item=dict(rows=[dict(a='卖炭翁，伐薪烧炭南山中。')],names=[])
        line='卖炭翁在南山里砍柴烧炭。'
        raw=line+'\n\n改写：'
        add_comparison(item,lambda _:[dict(c=raw,e='改写：'+line)])
        r=item['rows'][0]
        self.assertEqual((r['c'],r['e'],r['c_raw'],r['e_raw']),(line,line,raw,'改写：'+line))
        with self.assertRaises(ValueError):add_comparison(item,lambda _:[dict(c='改写：',e=line)])
        add_comparison(item,lambda _:[dict(c='前句。\n当前句。',e=line)])
        self.assertIn('输出格式需核对',r['c_issues'])
    def test_bad_format(self):
        with self.assertRaises(ValueError):target('一行。\n两行。')
        self.assertEqual(parse('改写：')[2],'格式异常')
        self.assertEqual(parse('重复\n改写：某句。')[2],'格式异常')
        with self.assertRaises(ValueError):folder('other')
    def test_context(self):
        class Stub:
            def apply_chat_template(self,chat,**kwargs):return chat[-1]['content']
        self.assertEqual(prompt(Stub(),['甲','乙','丙','丁'],1),'前句：甲\n后句：丙\n原句：乙')
