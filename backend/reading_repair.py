"""仅重做有问题的句子，再对整篇复核，保存首版供追溯。"""
import copy,json,sys
from concurrent.futures import ThreadPoolExecutor
from .reading_pool import Store,pool,client,check_lines,SYSTEM,Counter
from .core import ordered,metrics,validate,review

def repair(db,doc,ask):
    res=doc['result']
    rows=copy.deepcopy(res['rows'])
    for step in range(2):
        try:
            problems=[r for r in rows if r['issues']]
            todo=[dict(id=r['id'],text=r['a'],facts=r['facts'],names=r['names']) for r in problems]
            feedback=[dict(id=r['id'],上次改写=r['b'],问题=r['issues']) for r in problems]
            ans=ask('rewrite',dict(原文=doc['article'],逐句改写=todo,修正原因=feedback,全文上次改写=[r['b'] for r in rows]))
            for r,item in zip(problems,ordered(ans,todo,'改写')):
                y=item['text'].strip()
                r.update(b=y,metrics=metrics(y),revisions=r['revisions']+1)
            for r in rows:r['checks']=dict(rules=validate(r['a'],r['b'],r['names']))
            for stage in ('meaning','reading'):review(stage,rows,ask)
            for r in rows:r['issues']=[issue for issues in r['checks'].values() for issue in issues]
            if any(r['issues'] for r in rows):continue
            new=dict(res,rows=rows,status='ready',rounds=res['rounds']+step+1,first_review=res['rows'])
            check_lines(dict(doc,result=new))
            with db.connect() as conn,conn.cursor() as c:
                c.execute("""UPDATE reading_pool_v2 SET result=%s WHERE doc_id=%s AND result->>'$.status'='blocked'""",
                    (json.dumps(new,ensure_ascii=False),doc['id']))
                conn.commit()
            return len(rows)
        except (RuntimeError,ValueError,KeyError,AttributeError):break
    return 0

if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    SYSTEM['rewrite']+='\n参考前次改写和纠错意见，解决问题同时避免机械地反复使用同一主语，注意衔接。古诗文仅译当前句，禁止把相邻行的内容搬过来。'
    with Store().server() as db:
        docs=[d for d in pool(db) if d['result']['status']=='blocked' and 'first_review' not in d['result']]
        if '--current' in sys.argv:docs=[d for d in docs if d['category']=='时事']
        with ThreadPoolExecutor(max_workers=6) as tp:
            print('rescued',sum(tp.map(lambda d:repair(db,d,ask),docs)),flush=True)
        count=Counter()
        for d in pool(db):
            try:check_lines(d)
            except ValueError:continue
            count[d['category']]+=len(d['result']['rows'])
        print(count,sum(count.values()))
