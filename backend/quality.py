"""对冻结改写进行匿名双通道复核。按内容缓存，完整批次才可发布。"""
import json,random,sys,time
from concurrent.futures import ThreadPoolExecutor
from .core import SYSTEM,client,ordered
from .db import Store
from .reports import signature
from .rescore import verified
from .report_metrics import measure
from .primary_lex import read

SYSTEM['faith']='''你是严格的中文新闻和古诗翻译校对员。各条独立，只判断改写与原句的语义一致性。前后句只用于消歧。判断原文中的主语、人物身份、动作、时间、数量单位、适用人群、条件、否定、推测和因果。不得凭空加背景、动作或结果，不得把邻句内容也译出来。保留隐含主语或根据上下文合理补全、诗歌必要解释、同义转述不扣分。忽略标点及方括号样式。若原句是半句，按本行内容判断。faith=4 忠实，3 只有非关键细节略泛，2 遗漏或改变重要细节，1 主要事实错误、无依据新增事实、串句、主语残缺导致意义改变，0 无关或意思相反。2及以下为严重错误。返回 JSON {"rows":[{"id":1,"faith":4,"why":""}]}，按输入顺序原编号。若小于4，why必须具体指出哪一处原意变成了什么，中文一句话，不超过65字。不写分数解释。'''
SYSTEM['fluency']='''以小学六年级学生视角，只根据每条独立改写判断自然度和简洁度，忽略用于专名的方括号和单行诗句末尾逗号。自然度natural：4通顺地道、3略生硬、2明显别扭、1语病重、0无法理解。简洁度brief：4无赘述、3稍啰嗦、2有冗余、1重复很多、0完全失控。必须说明的内容和必要说明不因字数长被扣分。按输入顺序原编号输出 JSON {"rows":[{"id":1,"natural":4,"brief":4}]}。'''

def schema(db):
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS review_cache (
          key_sha CHAR(64) PRIMARY KEY, verdict JSON NOT NULL)""")
        q.execute("""CREATE TABLE IF NOT EXISTS review_batch (
          run_id VARCHAR(64) PRIMARY KEY, source_sha CHAR(64) NOT NULL,
          digest CHAR(64) NOT NULL, result JSON NOT NULL)""")
        q.execute("""CREATE TABLE IF NOT EXISTS review_audit (
          input_sha CHAR(64) PRIMARY KEY, decisions JSON NOT NULL, reviewer VARCHAR(30) NOT NULL)""")
        c.commit()

def adjudicate(db,items,reviews,decisions=None):
    key=signature([items,reviews])
    with db.connect() as c,c.cursor() as q:
        if decisions is not None:
            for k,v in decisions.items():
                if k not in reviews:raise ValueError('复核编号错误')
                validate('faith',v)
            q.execute("INSERT IGNORE INTO review_audit VALUES(%s,%s,'Codex')",(key,json.dumps(decisions,ensure_ascii=False)))
        q.execute('SELECT decisions FROM review_audit WHERE input_sha=%s',(key,))
        row=q.fetchone()
        if not row:raise ValueError('缺少本批次的语义复核记录')
        resolved=json.loads(row[0])
        if decisions is not None and resolved!=decisions:raise ValueError('复核冲突')
        c.commit()
    return {k:{**r,**(validate('faith',resolved[k]) if k in resolved else {})} for k,r in reviews.items()}

def jobs(groups):
    result=[]
    for j,g in enumerate(groups):
        def body(r):return ''.join(w for w,_ in r['parts'])
        def source(i):return body(groups[i]['rows'][0])
        for r in g['rows'][1:]:
            result.append((str(g['id'])+r['code'],dict(前句=source(j-1) if g['line']>1 else '',
                原句=source(j),后句=source(j+1) if g['line']<g['count'] else '',改写=body(r))))
    return result

def validate(stage,item):
    fields=['faith'] if stage=='faith' else ['natural','brief']
    if not isinstance(item,dict) or any(type(item.get(k))!=int or not 0<=item[k]<=4 for k in fields):
        raise ValueError('复核分值异常')
    out={k:item[k] for k in fields}
    if stage=='faith':
        why=item.get('why')
        if not isinstance(why,str) or len(why)>160 or (item['faith']<4 and not why.strip()):
            raise ValueError('语义扣分缺少依据')
        out['why']=why.strip() if item['faith']<4 else ''
    return out

def assess(db,items,ask):
    results={k:{} for k,x in items}
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT key_sha,verdict FROM review_cache')
        cache={k:json.loads(v) for k,v in q.fetchall()}
    for stage in ('faith','fluency'):
        todo={};mapping={}
        for key,x in items:
            payload=x if stage=='faith' else {'改写':x['改写']}
            h=signature(['deepseek-flash',SYSTEM[stage],payload])
            mapping[key]=h
            if h not in cache:todo[h]=payload
        order=list(todo);random.Random(571).shuffle(order)
        def submit(keys):
            tasks=[dict(id=j,**todo[h]) for j,h in enumerate(keys,1)]
            for attempt in range(3):
                try:
                    rows=ordered(ask(stage,dict(样本=tasks)),tasks,stage)
                    scored={h:validate(stage,v) for h,v in zip(keys,rows,strict=True)}
                    break
                except (RuntimeError,ValueError):
                    if attempt==2:raise
                    time.sleep(1+attempt)
            with db.connect() as c,c.cursor() as q:
                q.executemany('INSERT IGNORE INTO review_cache VALUES(%s,%s)',[(h,json.dumps(v,ensure_ascii=False)) for h,v in scored.items()])
                c.commit()
        with ThreadPoolExecutor(max_workers=5) as ex:
            list(ex.map(submit,[order[i:i+6] for i in range(0,len(order),6)]))
        with db.connect() as c,c.cursor() as q:
            q.execute('SELECT key_sha,verdict FROM review_cache')
            cache={k:json.loads(v) for k,v in q.fetchall()}
        for k,h in mapping.items():results[k].update(validate(stage,cache[h]))
        print(stage,len(order),'new',len(items),'checked',flush=True)
    return results

def grade(review,metrics,source_terms):
    r={**validate('faith',review),**validate('fluency',review)}
    outside=metrics['total']-metrics['inside']
    # 固定原句分母，避免补写简单词抬分。短句分母下限为 6。
    vocab=max(0,1-outside/max(6,source_terms))
    r['vocab']=round(100*vocab,1)
    r['failed']=r['faith']<=2
    r['total']=None if r['failed'] else round((45*r['faith']+20*r['natural']+10*r['brief'])/4+25*vocab,1)
    return r

def publish(db,run,digest,groups,reviews):
    primary={w:(1,) for w,lv in read(db).items() if min(lv)<=3}
    out={}
    for g in groups:
        source=''.join(w for w,_ in g['rows'][0]['parts'])
        n=measure(source,primary)['total']
        for r in g['rows'][1:]:
            k=str(g['id'])+r['code']
            out[k]=grade(reviews[k],r['metrics'],n)
    if len(groups)!=36 or set(reviews)!=set(out):raise ValueError('复核数量不符')
    value=signature([digest,out])
    with db.connect() as c,c.cursor() as q:
        if run=='live' and verified(q)[-1]!=digest:raise ValueError('评分期间报告已更改')
        q.execute('SELECT digest FROM review_batch WHERE run_id=%s FOR UPDATE',(run,))
        existing=q.fetchone()
        if existing and existing[0]!=value:raise ValueError('复核已存在，拒绝覆盖')
        if not existing:q.execute('INSERT INTO review_batch VALUES(%s,%s,%s,%s)',(run,digest,value,json.dumps(out,ensure_ascii=False)))
        if fetch(q,run,digest)!=out:raise ValueError('复核入库校验错误')
        c.commit()
    return out

def fetch(q,run,digest):
    q.execute('SELECT source_sha,digest,result FROM review_batch WHERE run_id=%s',(run,))
    row=q.fetchone()
    if not row:return None
    results=json.loads(row[2])
    if row[0]!=digest or signature([digest,results])!=row[1]:raise ValueError('复核来源不一致')
    return results

def attach(q,groups,digest):
    data=fetch(q,'live',digest)
    if data is None:return
    if set(data)!={k for k,_ in jobs(groups)}:raise ValueError('复核缺行')
    for g in groups:
        for r in g['rows'][1:]:r['review']=data[str(g['id'])+r['code']]

if __name__=='__main__':
    db=Store()
    schema(db)
    with db.connect() as c,c.cursor() as q:
        _,versions,_,digest=verified(q)
    groups=versions['latest']
    reviews=assess(db,jobs(groups),client(sys.stdin.readline().strip()))
    for k,r in reviews.items():
        if r['faith']<4:print(k,r['faith'],r['why'])
    if '--publish' in sys.argv:
        reviews=adjudicate(db,jobs(groups),reviews)
        print('published',len(publish(db,'live',digest,groups,reviews)))
