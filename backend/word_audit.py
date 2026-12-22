"""离线复核学生输出。只用于对照试验，不将教师答案输入学生。"""
import sys
from concurrent.futures import ThreadPoolExecutor
from .word_trial import Store,key,words,retrieve,save,sha,client,validate,review

def audit(db,ask,rows,tag):
    def job(pair):
        k=sha([tag,'review',pair])
        got=retrieve(db,k)
        if got is not None:return got
        for j in range(2):
            try:
                batch=[dict(id=i+1,a=a,b=b,checks={'rules':validate(a,b,[])}) for i,(a,b) in enumerate(pair)]
                for stage in ('meaning','reading'):review(stage,batch,ask)
                checks=[r['checks'] for r in batch]
                save(db,k,checks)
                return checks
            except (RuntimeError,ValueError):
                if j:raise
    with ThreadPoolExecutor(max_workers=5) as tp:
        jobs={}
        for start in range(0,len(rows),2):
            for mode in range(3):
                pair=tuple((r['a'],r['student'][mode]) for r in rows[start:start+2])
                if pair not in jobs:jobs[pair]=tp.submit(job,pair)
                for r in rows[start:start+2]:r.setdefault('audit',[]).append(pair)
        for i,r in enumerate(rows):
            r['audit']=[jobs[p].result()[i%2] for p in r['audit']]
            if any(any(c.values()) for c in r['audit']):print(i+1,r['audit'])
    return rows

if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    with Store().server() as db:
        tag=key(words(db))
        k=sha([tag,'audited'])
        if not retrieve(db,k):
            rows=audit(db,ask,retrieve(db,tag),tag)
            save(db,k,rows)
        print('verified',len(retrieve(db,k)))
