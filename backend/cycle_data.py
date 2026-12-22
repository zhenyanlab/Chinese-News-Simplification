"""按篇隔离，冻结 5×100 和固定的 20 题。MySQL 负责版本与样本，文件仅作导出。"""
import sys,random,subprocess,json
from collections import defaultdict,Counter
from .reading_pool import Store,pool,check_lines,norm,blocked,digest,ROOT
from .process_format import sha

def select(docs):
    groups=defaultdict(list)
    src=blocked()
    tgt=set()
    held={'图书馆周末延时开放':5,'湿地迎来迁徙候鸟':5,'小池':4,'答谢中书书':6}
    val=[]
    for d in sorted(docs,key=lambda x:(x['title'] not in held,x['title'])):
        try:check_lines(d)
        except ValueError:continue
        rows=d['result']['rows']
        if any(norm(r['a']) in src for r in rows):continue
        bucket=[]
        for r in rows:
            a,b=norm(r['a']),norm(r['b'])
            if a==b or b in tgt or not b:continue
            src.add(a)
            tgt.add(b)
            bucket.append((d['id'],r['id']))
        if d['title'] in held:
            n=held[d['title']]
            val+= [bucket[round(i*(len(bucket)-1)/(n-1))] for i in range(n)]
        else:groups[d['category']].extend(bucket)
    if len(val)!=20:raise ValueError('固定验证篇目缺失')
    rng=random.Random(314)
    for k in sorted(groups):rng.shuffle(groups[k])
    # 尽量多收录有来源的短讯。每轮四类均出现，模拟新闻只补足其余名额。
    counts={'文言文':6,'古诗':42,'时事':min(35,len(groups['时事'])//5)}
    counts['新闻']=100-sum(counts.values())
    if any(n<=0 or len(groups[k])<n*5 for k,n in counts.items()):
        raise ValueError(str({k:len(x) for k,x in groups.items()}))
    selected=[(0,i,*v) for i,v in enumerate(val,1)]
    for turn in range(1,6):
        batch=[]
        for k,n in counts.items():batch+=groups[k][(turn-1)*n:turn*n]
        rng.shuffle(batch)
        selected.extend((turn,i,*v) for i,v in enumerate(batch,1))
    return selected

def expand(docs,chosen):
    byid={d['id']:d for d in docs}
    out=[]
    for turn,i,key,j in chosen:
        d=byid[key]
        lines=d['article'].splitlines()
        r=d['result']['rows'][j-1]
        out.append(dict(round=turn,position=i,doc=key,title=d['title'],category=d['category'],source=d['source'],
                        sentence=j,lines=lines,original=lines[j-1],answer=r['b'],teacher=d['result']['teacher']))
    return out

def verify(data):
    if [(x['round'],x['position']) for x in data]!=[(k,i) for k in range(6) for i in range(1,101 if k else 21)]:
        raise ValueError('批次不完整')
    if len({norm(x['original']) for x in data})!=520 or len({norm(x['answer']) for x in data})!=520:
        raise ValueError('重复样本')
    seen=blocked()
    for phase in (False,True):
        current=set()
        for x in data:
            if bool(x['round'])!=phase:continue
            if (x['original']!=x['lines'][x['sentence']-1] or x['teacher']!='deepseek-flash'
                or not norm(x['answer']) or norm(x['answer'])==norm(x['original'])):raise ValueError('错误配对')
            current.update(map(norm,x['lines']))
        if seen & current:raise ValueError('跨集合上下文泄漏')
        seen.update(current)
    for t in range(6):
        if len({x['category'] for x in data if x['round']==t})!=4:raise ValueError('题型缺失')

def freeze(db):
    docs=pool(db)
    with db.connect() as con,con.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS reading_release_v2(
            turn TINYINT NOT NULL, pos SMALLINT NOT NULL, doc_id CHAR(64) NOT NULL, seq SMALLINT NOT NULL,
            fingerprint CHAR(64) NOT NULL, PRIMARY KEY(turn,pos), UNIQUE(doc_id,seq))""")
        def read():
            cur.execute('SELECT turn,pos,doc_id,seq,fingerprint FROM reading_release_v2 ORDER BY turn,pos')
            return cur.fetchall()
        items=read()
        if not items:
            rows=select(docs)
            data=expand(docs,rows)
            verify(data)
            cur.executemany('INSERT INTO reading_release_v2 VALUES(%s,%s,%s,%s,%s)',[(*row,sha(x)) for row,x in zip(rows,data,strict=True)])
            items=read()
        data=expand(docs,[r[:4] for r in items])
        verify(data)
        for x,r in zip(data,items,strict=True):
            if sha(x)!=r[-1]:raise ValueError('版本漂移')
        for d in docs:
            if d['id'] in {x['doc'] for x in data}:check_lines(d)
        con.commit()
    return data

def export(data):
    verify(data)
    for tag,part in [('train',data[20:]),('valid',data[:20])]:
        path=ROOT/'output'/f'cycle-v2-{tag}.jsonl'
        path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in part),encoding='utf8')
        if [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()]!=part:raise ValueError('导出不一致')
        print(tag,len(part),len({x['doc'] for x in part}),Counter(x['category'] for x in part),sha(part),flush=True)
    print('sources',[(x['title'],x['source']) for x in {d['doc']:d for d in data if d['category']=='时事'}.values()],flush=True)

if __name__=='__main__':
    with Store().server() as db:data=freeze(db)
    export(data)
    if '--train' in sys.argv:
        subprocess.run([str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-u','-m','backend.cycle_gpu'],
                       input=json.dumps(data).encode(),check=True,cwd=ROOT)
