"""按需查词的路由、校验和异常回滚。模型替身只用于分支测试。"""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from fastapi import FastAPI
from backend.demand import routes,Query,targets,compute
from backend.db import Store

def token(w,a=0,locked=False):
    return dict(word=w,pos='v',start=a,end=a+len(w),locked=locked)

class Routing(unittest.TestCase):
    def test_protect(self):
        for s,word,ts in [('他前往','前往',[token('前往',1,True)]),('“前往”','前往',[token('前往',1)]),('可能','可能',[token('可能')])]:
            with self.assertRaises(ValueError):targets(Query(text=s,word=word),ts,set())
    def test_placement(self):
        query=Query(text='修缮后还要修缮',word='修缮',offset=5)
        self.assertEqual([r['start'] for r in targets(query,[token('修缮'),token('修缮',5)],set())],[5])
    def test_no_wordnet_one_batch(self):
        ops=[]
        def ask(data):
            ops.append(data['op'])
            if data['op']=='bert':return [.95]*len(data['jobs'])
            return [dict(sense='无',words=[],primary=[]) for x in data['items']]
        lib={'去','到','学校'}
        with patch('backend.h_news.synonyms',side_effect=AssertionError),patch('backend.h_wordnet.synonyms',side_effect=AssertionError):
            x=Query(text='前往学校')
            data=compute(x,targets(x,[token('前往')],lib),lib,ask,lambda k:None)
            self.assertEqual(data['calls'],0)
            y=Query(text='修缮，修葺。')
            data=compute(y,targets(y,[token('修缮'),token('修葺',3)],lib),lib,ask,lambda k:None)
            self.assertEqual((data['calls'],data['generated']),(1,2))
            self.assertEqual(ops,['bert','generate'])
    def test_context_repeat_and_failure(self):
        calls=[]
        def ask(req):
            if req['op']=='bert':return [.95]
            calls.append(req)
            if len(calls)==1:raise RuntimeError('unavailable')
            return [dict(words=['修理'],sense='修房',primary=['修理'])]
        app=FastAPI()
        with tempfile.TemporaryDirectory() as folder:
            db=Store(test=True)
            db.data=Path(folder)/'isolated'
            routes(app,db,lambda x:[token('修缮')],ask,lambda q:{'修理','房屋','学校'})
            with db.server(),TestClient(app) as c:
                def send(s):return c.post('/api/words',json={'text':s,'word':'修缮'})
                self.assertEqual(send('').status_code,422)
                self.assertEqual(send('学校').status_code,422)
                self.assertEqual(send('修缮房屋').status_code,503)
                with db.connect() as con,con.cursor() as q:
                    for table in ['live_syn_cache','live_syn_result']:
                        q.execute('SELECT COUNT(*) FROM '+table)
                        self.assertEqual(q.fetchone()[0],0)
                with ThreadPoolExecutor(max_workers=2) as ex:
                    pair=[r.json() for r in ex.map(send,['修缮房屋']*2)]
                self.assertEqual(sorted(v['calls'] for v in pair),[0,1])
                self.assertEqual(send('修缮学校').json()['calls'],1)
                self.assertEqual(len(calls),3)
                self.assertEqual(c.get('/api/words/'+pair[0]['id']).json(),pair[0])
                self.assertEqual(c.get('/api/words/nothing').status_code,404)
