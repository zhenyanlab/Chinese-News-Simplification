import unittest
from backend.core import simplify,validate,sentences,prepare
from backend.export import render

def response(stage,data):
    if stage=='understand':
        return {'rows':[{'id':r['id'],'facts':[r['text']],'names':[]} for r in data['原句']]}
    if stage in ('meaning','reading'):
        return {'rows':[{'id':r['id'],'issues':[]} for r in data['待检查']]}

class TestNews(unittest.TestCase):
    def test_source(self):
        self.assertEqual(sentences(prepare('[今天下雨。]\n明天放晴！')),['“今天下雨。”','明天放晴！'])
        with self.assertRaises(ValueError):prepare('  ')
    def test_facts(self):
        for b in ['[北京]有5人。','[上海]有4人。','北京有4人。','[北京]有4人和两列车。']:
            self.assertTrue(validate('北京有4人。',b,['北京']))
    def test_order(self):
        with self.assertRaises(ValueError):
            simplify('起风了。下雨了。',[],lambda stage,data:response(stage,data) or {'rows':[{'id':2,'text':'下雨。'},{'id':1,'text':'起风。'}]})
    def test_retry(self):
        def ask(stage,data):
            if stage!='rewrite':return response(stage,data)
            if data['修正原因']:
                self.assertEqual([r['id'] for r in data['逐句改写']],[2])
                return {'rows':[{'id':2,'text':'来了2人。'}]}
            return {'rows':[{'id':1,'text':'下雨。外面很冷。'},{'id':2,'text':'来了3人。'}]}
        row=simplify('下雨又冷。来了2人。',[],ask)
        self.assertEqual(row['rounds'],2)
        self.assertEqual(render(row)[1].splitlines(),['A1　下雨又冷。','B1　下雨。外面很冷。','---','A2　来了2人。','B2　来了2人。','---'])
        row['rows'].reverse()
        with self.assertRaises(ValueError):render(row)
    def test_reading_is_independent(self):
        stages=[]
        def ask(stage,data):
            stages.append(stage)
            if stage=='rewrite':
                self.assertEqual(data['逐句改写'][0]['facts'],[data['逐句改写'][0]['text']])
                if data['修正原因']:
                    self.assertEqual([r['id'] for r in data['逐句改写']],[2])
                    self.assertIn('指代',str(data['修正原因']))
                    return {'rows':[{'id':2,'text':'学校通知大家放假。'}]}
                return {'rows':[{'id':1,'text':'下雨了。'},{'id':2,'text':'他们通知大家放假。'}]}
            reply=response(stage,data)
            if stage=='reading':
                self.assertEqual(set(data),{'待检查'})
                self.assertEqual(set(data['待检查'][0]),{'id','b'})
                if stages.count('reading')==1:reply['rows'][1]['issues']=['他们指代不明']
            return reply
        result=simplify('下雨了。学校通知放假。',[],ask)
        self.assertEqual(stages,['understand','rewrite','meaning','reading','rewrite','meaning','reading'])
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['rows'][1]['b'],'学校通知大家放假。')
        self.assertEqual(result['rows'][1]['metrics']['longest'],8)
        self.assertEqual(result['rows'][1]['checks']['reading'],[])
        self.assertEqual(result['rows'][1]['revisions'],1)
        self.assertEqual(result['rows'][0]['revisions'],0)

    def test_missing_review(self):
        for missing in ('understand','meaning','reading'):
            def ask(stage,data):
                if stage==missing:return {'rows':[]}
                return response(stage,data) or {'rows':[{'id':1,'text':'下雨。'}]}
            with self.assertRaises(ValueError):simplify('下雨。',[],ask)

    def test_blocked_on_semantic_change_or_lost_name(self):
        def ask(stage,data):
            if stage=='understand':return {'rows':[{'id':1,'facts':['小林可能参加'],'names':['小林']}]}
            if stage=='meaning':return {'rows':[{'id':1,'issues':['可能变成肯定']}]}
            return response(stage,data) or {'rows':[{'id':1,'text':'他一定来。'}]}
        result=simplify('小林可能来。',[],ask)
        self.assertEqual(result['status'],'blocked')
        checks=result['rows'][0]['checks']
        self.assertTrue(checks['rules'])
        self.assertEqual(checks['meaning'],['可能变成肯定'])
        with self.assertRaises(ValueError):render(result)
    def test_local_is_independent(self):
        from backend.local_model import add_comparison
        item={'raw':'来了2人。','names':[],'status':'ready','rows':[{'id':1,'a':'来了2人。','b':'有2人来了。','issues':[]}]}
        def model(lines):
            self.assertEqual(lines,['来了2人。'])
            return [{'c':'来了3人。','e':'改写：来了2人。'}]
        add_comparison(item,model)
        self.assertTrue(item['rows'][0]['c_issues'])
        self.assertEqual(item['rows'][0]['issues'],[])
        html,plain=render(item)
        self.assertIn('C1　来了3人。',plain)
        self.assertIn('E1　来了2人。',plain)
        self.assertIn('C 待核对',html)
        self.assertEqual(item['rows'][0]['e_issues'],[])
        self.assertEqual(item['student']['name'],'Qwen3.5-4B')
        with self.assertRaises(ValueError):add_comparison(item,lambda lines:[{'c':'来了3人。'}])
        legacy={**item,'student':{'name':'原有记录','adapter':'old'}}
        self.assertNotIn('E1　',render(legacy)[1])
        with self.assertRaises(ValueError):add_comparison(item,lambda lines:[])
