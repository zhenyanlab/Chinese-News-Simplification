"""新增语料池。每篇建独立记录，成功复核的完整文章才能进入训练。"""
import re,sys,json,hashlib,unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from .core import SYSTEM,ROOT,client,simplify,validate,sentences,prepare
from .lessons import TRAIN,VALID,samples
from .db import Store
from tests.process_inputs import CASES

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s) if c.isalnum())
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def blocked():
    base=set()
    for split in (TRAIN,VALID):
        base.update(norm(a[i]) for a,i,_ in samples(split))
    base.update(norm(a[i]) for a,i in CASES)
    return base
def pool(db):
    with db.connect() as conn,conn.cursor() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS reading_pool_v2(
            doc_id CHAR(64) PRIMARY KEY, category VARCHAR(24) NOT NULL, title VARCHAR(160) NOT NULL,
            source VARCHAR(1024) NOT NULL, article TEXT NOT NULL, result JSON NOT NULL,
            created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        c.execute('SELECT doc_id,category,title,source,article,result FROM reading_pool_v2 ORDER BY category,title')
        return [dict(id=i,category=k,title=t,source=s,article=a,result=json.loads(r)) for i,k,t,s,a,r in c.fetchall()]

def save(db,doc):
    with db.connect() as conn,conn.cursor() as c:
        c.execute('INSERT INTO reading_pool_v2(doc_id,category,title,source,article,result) VALUES(%s,%s,%s,%s,%s,%s)',
            (doc['id'],doc['category'],doc['title'],doc['source'],doc['article'],json.dumps(doc['result'],ensure_ascii=False)))
        conn.commit()

def check_lines(doc):
    src=doc['article'].splitlines()
    rr=doc['result']
    lines=rr['rows']
    if rr.get('raw')!=doc['article'] or [r['a'] for r in lines]!=src or [r['id'] for r in lines]!=list(range(1,len(src)+1)):
        raise ValueError('unaligned')
    if doc['category'] in ('新闻','时事') and not 400<=len(''.join(src))<=500:raise ValueError('length')
    for r in lines:
        if r['issues'] or validate(r['a'],r['b'],[]) or any(r['checks'].values()):raise ValueError('review')
        if not norm(r['b']) or len(r['b'])>180:raise ValueError('output length')
    if rr['status']!='ready':raise ValueError('blocked')

def classics():
    from .classics_source import POEMS,PROSE
    for category,library in [('古诗',POEMS),('文言文',PROSE)]:
        for line in library.strip().splitlines():
            if not line:continue
            name,source,body=line.split('|')
            yield category,name,source,body.split('/')

def evaluate(db,ask,docs):
    known={d['id'] for d in pool(db)}
    held=blocked()
    jobs=[]
    for cat,title,src,lines in docs:
        text='\n'.join(lines)
        token=digest('v2:'+cat+':'+title)
        if token in known:continue
        if sentences(prepare(text))!=lines or len({norm(s) for s in lines})!=len(lines) or any(norm(s) in held for s in lines):
            print('skip',title,flush=True)
            continue
        jobs.append(dict(id=token,category=cat,title=title,source=src,article=text))
    def process(d):
        for attempt in (1,2):
            try:
                r=simplify(d['article'],[],ask)
                d['result']=dict(r,teacher='deepseek-flash')
                save(db,d)
                return r['status'],len(r['rows'])
            except (ValueError,RuntimeError) as exc:
                if attempt==2:return str(exc),0
    with ThreadPoolExecutor(max_workers=5) as tp:
        count=Counter()
        futures={tp.submit(process,d):d['title'] for d in jobs}
        for i,f in enumerate(as_completed(futures),1):
            status,n=f.result()
            count[status]+=n or 1
            if status!='ready':print(futures[f],status,flush=True)
            if i%8==0 or i==len(jobs):print(i,len(jobs),count,flush=True)

if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    SYSTEM['rewrite']+='\n如果是古诗文，每行只翻译当前句，用自然白话，结合前后文还原指代。不能把上句或下句也译进来，不作赏析或讲解。感叹、设问保留语气，不能把诗人和诗中人物混为一人。'
    SYSTEM['understand']+='\n古诗文须依上下文理解。人物称呼、普通事物不是专名。每行 names 只能逐字摘取当前编号内实际出现的专名，严禁根据上下句补齐简称，严禁从其他行复制地名。'
    with Store().server() as db:
        if 'classics' in sys.argv:evaluate(db,ask,classics())
        if 'news' in sys.argv:
            from .news_pool import generate
            evaluate(db,ask,generate(db,ask))
        if 'current' in sys.argv:
            from .news_pool import generate
            evaluate(db,ask,generate(db,ask,True))
