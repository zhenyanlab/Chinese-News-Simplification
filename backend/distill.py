"""Flash 输出蒸馏。每篇独立调用，不给教师任何示例答案。"""
import hashlib,json,sys
from concurrent.futures import ThreadPoolExecutor
from .lessons import TRAIN,VALID
from .core import ROOT,client,simplify
from .db import Store

def articles(split):
    return ['\n'.join(line.partition('|')[0].replace('[','').replace(']','')
                      for line in article.splitlines()) for article in split.split('\n\n')]

def key(text):
    return hashlib.sha256(('flash-v2:'+text).encode()).hexdigest()

def data(store):
    with store.connect() as con,con.cursor() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS flash_lessons(
            source_id CHAR(64) PRIMARY KEY, result JSON NOT NULL, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        c.execute('SELECT source_id,result FROM flash_lessons')
        return {k:json.loads(v) for k,v in c.fetchall()}

def teach(store,ask):
    known=data(store)
    def task(text):
        if key(text) in known:return 'cached'
        try:
            row=simplify(text,[],ask)
            if [r['a'] for r in row['rows']]!=text.splitlines():return 'unaligned'
            if row['status']!='ready':return 'blocked'
            with store.connect() as con,con.cursor() as c:
                c.execute('INSERT INTO flash_lessons(source_id,result) VALUES(%s,%s)',
                          (key(text),json.dumps(dict(**row,model='deepseek-flash'),ensure_ascii=False)))
                con.commit()
            return 'saved'
        except (ValueError,RuntimeError) as exc:
            return str(exc)
    with ThreadPoolExecutor(max_workers=3) as pool:
        from collections import Counter
        counts=Counter()
        for i,result in enumerate(pool.map(task,articles(TRAIN)),1):
            counts[result]+=1
            if i%8==0:print(i,counts,flush=True)
        print('teacher:',counts)

def pairs(store):
    records=data(store)
    out=[]
    for text in articles(TRAIN):
        if key(text) not in records:continue
        row=records[key(text)]
        if row['status']!='ready' or row['raw']!=text:raise ValueError('教学记录不一致')
        for i,r in enumerate(row['rows']):
            out.append([text.splitlines(),i,r['b']])
    if len(out)<30:raise ValueError('通过检查的教师样本不足')
    return out

if __name__=='__main__':
    with Store().server() as db:
        if '--teach' in sys.argv:teach(db,client(sys.stdin.readline().strip()))
        examples=pairs(db)
        print('Flash rows:',len(examples))
