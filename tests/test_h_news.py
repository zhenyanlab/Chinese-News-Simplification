"""106 分支。规则单测不加载模型。--real 对临时输入执行远程真实推理，不写生产表。"""
import sys,unittest
from unittest.mock import patch
from backend.h_news import propose,syntax,rank
from backend.publish_h import Store,generate,news_predict,primary

class NewsTest(unittest.TestCase):
    def test_condition(self):
        q='如果开会，大家将讨论此事。'
        self.assertEqual(syntax(q,[dict(word='将',pos='d',start=q.index('将'))],[])[1],'如果开会，大家就讨论此事。')
        for s in ['如果下雨，大家可能将比赛取消。','如果有空，我们将书本带上。','“若下雨，比赛将取消。”']:
            self.assertEqual(syntax(s,[],[])[1],s)

    def test_quotes(self):
        for s in ['“尚未”','消息称：“尚未','《尚未》','[尚未]']:
            i=s.index('尚未')
            self.assertFalse(propose(s,[dict(start=i,end=i+2,pos='d',word='尚未',locked=False)],{}))

    def test_not_completed(self):
        for p in ['明天将','可能','未','打算','计划','预计','希望']:
            q=p+'新增电梯3台。'
            self.assertEqual(syntax(q,[dict(word='电梯',pos='n')],[])[1],q)

    @patch('backend.h_news.freq',return_value=4.0)
    def test_negative_scope(self,_freq):
        toks=[dict(word='未',pos='d',start=0,end=1,locked=True),dict(word='到场',pos='v',start=1,end=3,locked=False)]
        self.assertFalse(propose('未到场的设备',toks,{}))
        words=propose('未到场的学生',toks,{})[0]['pool']
        self.assertTrue(words and all(w.startswith('没') for w in words))

    @patch('backend.h_news.freq',return_value=4.0)
    def test_semantic_gate(self,_freq):
        for cos,hit in [(.99,False),(.7,True),(.98,True)]:
            r=dict(start=0,end=2,old='协助',pool={'帮助':'词网'},freq=1,choices=[],chosen=None)
            rank('协助',r,dict(proposals=[],candidates={'帮助':dict(cos=cos,mlm=.2,predicted=hit)}),{'帮助'})
            self.assertEqual(r['chosen'],'帮助' if hit and cos>.89 else None)

    def test_no_shortcuts(self):
        self.assertEqual(syntax('医院将为村民提供帮助。',[],[])[1],'医院将为村民提供帮助。')
        self.assertFalse(propose('只有', [dict(word='只有',start=0,end=2,pos='c',locked=True)],{}))

def real():
    examples=[
        ('医院将为村民提供帮助。',['为村民提供帮助']),
        ('校方尚未决定是否购置电脑。',['学校','还没','决定','电脑']),
        ('王老师说：“校方尚未决定是否取消比赛。”',['“校方尚未决定是否取消比赛。”']),
        ('若明天下雨，比赛将取消。',['如果','就取消']),
        ('学校计划购置图书30本。',['计划','30本']),
        ('预计明年新增电梯3台。',['预计','3台']),
        ('车站仅在上午办理业务。',['上午']),
        ('未到场的家长可在5天内申请退款。',['没','5天','申请']),
        ('工厂无法确定是否安装完毕。',['确定']),
        ('由于路面积水，公交车可能晚点。',['可能']),
        ('园区定于周五开放，游客需要提前登记。',['周五','提前登记']),
        ('车辆在隧道内发生故障。',['隧道']),
        ('旅客只能在指定地点上车。',['只能','指定地点']),
        ('明天上午暂时停运。',['明天上午','暂时']),
        ('操场将于下周开始维修。',['下周','维修']),
        ('新规定不会改变每周的开放时间。',['不会','每周']),
    ]
    lib=primary(Store())
    rows=generate([a for a,_ in examples],lib,news_predict)
    for (src,keep),row in zip(examples,rows,strict=True):
        t=row['trace']
        print(src,'->',t['output'])
        assert all(k in t['output'] for k in keep),t['output']
        assert '为村民帮助' not in t['output'] and '预计明年新加了' not in t['output']
    assert any(x['mlm']>0 for r in rows for step in r['trace']['steps'] for x in step['choices'])
    print('PASS real LTP / BERT news',len(rows),'sentences')

if __name__=='__main__':
    if '--real' in sys.argv:real()
    else:unittest.main()
