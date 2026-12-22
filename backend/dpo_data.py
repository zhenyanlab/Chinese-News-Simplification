"""用已有短文的语境制作偏好对。生成、盲选分两次请求。"""
import sys,json,re,random,subprocess
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
from .core import client,SYSTEM,ROOT,validate,ordered
from .process_format import sha,target
from .cycle_data import freeze,Store,blocked,norm

SYSTEM['contrast']='''为小学六年级中文简化任务写两个候选答案。每条只改写当前句，结合前后句理解指代，不搬用邻句内容。数字、单位、否定、时间、范围、人物关系、消息来源、可能性均须保留。专名沿用参考答案中原有方括号，不多加；普通名词不标。古诗只译本行，保持语气，不赏析。参考答案可改进。
第一句用自然口语，尽量把公文套话、抽象难词变成生活中的具体动作，复杂结构可拆开，简洁流畅，保持原意第一。第二句是基本忠实但不够好的版本，保留较难的书面表达、文言词、抽象名词或不自然语序，避免只改标点。两个答案都不写标题、解释或多余标签，尽量长度相近，不要把差答案故意写长。每条对应 JSON {"rows":[{"id":1,"easy":"正文","literal":"正文"}]}。'''
SYSTEM['prefer']='''你是独立小学语文编辑。阅读原句和上下文，判断甲、乙中哪个更适合作为本行的白话改写。先看忠实度，不能增加人物、解释、动作、错误因果或搬来相邻句的内容，保留限定与语气。再选普通孩子听得懂、句子简明、用词生活化的一方。古诗要译对人物和意象。两者都不可靠或只有标点差异就选平。回答 JSON {"rows":[{"id":1,"pick":"甲或乙或平","why":"一句简短具体的理由"}]}。'''
def ctx(x):
    a=x['lines'];i=x['sentence']-1
    return dict(前句=a[i-1] if i else '',原句=a[i],后句=a[i+1] if i+1<len(a) else '')
def ok(x,y):
    if not isinstance(y,str) or not y or len(y)>140 or any(k in y for k in ['\n','改写：','改写:','原句：']):return False
    required=re.findall(r'\[([^\[\]]+)\]',x['answer'])
    return not validate(x['original'],y,required) and norm(y)
def uid(x):
    return sha([x['doc'],x['sentence'],x['original'],x['answer'],'dpo-1'])
def tables(db):
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS dpo_pair (
            sample_id CHAR(64) PRIMARY KEY, split_name VARCHAR(12), payload JSON NOT NULL,
            created TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB""")
        q.execute("""CREATE TABLE IF NOT EXISTS dpo_manifest (
            run_id VARCHAR(32) PRIMARY KEY, members JSON NOT NULL, digest CHAR(64) NOT NULL) ENGINE=InnoDB""")
        c.commit()
def accepted(db):
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT sample_id,payload FROM dpo_pair')
        return {k:json.loads(v) for k,v in q.fetchall()}
def make(db,ask,xs,n):
    rng=random.Random(sha([uid(x) for x in xs]))
    tasks=[dict(id=i,**ctx(x),参考=x['answer']) for i,x in enumerate(xs,1)]
    draft=ordered(ask('contrast',dict(样本=tasks,批次=n)),tasks,'候选')
    candidates=[];src={}
    for r,x in zip(draft,xs):
        a,b=r.get('easy'),r.get('literal')
        if not ok(x,a):a=x['answer']
        if not ok(x,b) or norm(a)==norm(b):b=x['answer']
        if not ok(x,a) or not ok(x,b) or norm(a)==norm(b):continue
        if rng.random()<.5:a,b=b,a
        candidates.append(dict(id=r['id'],**ctx(x),甲=a,乙=b))
        src[r['id']]=x
    if not candidates:return
    decisions=ordered(ask('prefer',dict(候选=candidates)),candidates,'偏好')
    with db.connect() as c,c.cursor() as q:
        for d,t in zip(decisions,candidates):
            if d.get('pick') not in ('甲','乙') or not d.get('why'):continue
            x=src[d['id']]
            p=d['pick']
            payload=dict(chosen=t[p],rejected=t['乙' if p=='甲' else '甲'],reason=d['why'],judge='deepseek-flash',pick=p)
            q.execute('INSERT INTO dpo_pair VALUES(%s,%s,%s,DEFAULT)',(uid(x),'train' if x['round'] else 'valid',json.dumps(payload,ensure_ascii=False)))
        c.commit()
def collect(db,ask,data):
    order=list(data[20:]);random.Random(314).shuffle(order)
    for n in range(1,4):
        ready=accepted(db)
        pending=[x for x in data[:20] if uid(x) not in ready]
        count=sum(uid(x) in ready for x in order)
        if count<100:pending.extend([x for x in order[(n-1)*150:n*150] if uid(x) not in ready])
        if not pending:return
        with ThreadPoolExecutor(max_workers=6) as tp:
            jobs=[tp.submit(make,db,ask,pending[j:j+5],n) for j in range(0,len(pending),5)]
            for j,f in enumerate(as_completed(jobs),1):
                try:f.result()
                except (RuntimeError,ValueError) as e:print('batch skipped',type(e).__name__)
                if j%8==0 or j==len(jobs):print(n,j,len(jobs),len(accepted(db)),flush=True)

def verify(pairs):
    if len(pairs)!=120 or [p['split'] for p in pairs]!=['valid']*20+['train']*100:raise ValueError('偏好对数量错误')
    seen=blocked()
    originals=set()
    for phase in [pairs[:20],pairs[20:]]:
        current=set()
        for x in phase:
            a=x['lines'];i=x['sentence']-1
            if x['original']!=a[i] or norm(a[i]) in originals:raise ValueError('原句重复或错位')
            originals.add(norm(a[i]))
            current.update(map(norm,a))
            if norm(x['chosen'])==norm(x['rejected']) or not all(ok(x,x[k]) for k in ['chosen','rejected']):raise ValueError('偏好对不合格')
        if current & seen:raise ValueError('跨集合泄漏')
        seen.update(current)
def release(db,data):
    known={uid(x):x for x in data}
    ready=accepted(db)
    with db.connect() as c,c.cursor() as q:
        q.execute("SELECT members,digest FROM dpo_manifest WHERE run_id='screened1' FOR UPDATE")
        stored=q.fetchone()
        if stored:keys=json.loads(stored[0])
        else:
            keys=[uid(x) for x in data[:20] if uid(x) in ready]
            if len(keys)<20:raise ValueError(f'valid {len(keys)}')
            order=list(data[20:]);random.Random(314).shuffle(order)
            # 去除照录原句、抽查时发现的误译及指代不清的候选。保留初选清单供复查。
            excluded={'白头搔更短','泥融飞燕子','孤蓬万里征','我言秋日胜春朝','路人借问遥招手','弹琴复长啸','为有暗香来'}
            keys+=[uid(x) for x in order if uid(x) in ready
                   and norm(x['original']) not in excluded
                   and norm(x['original'])!=norm(ready[uid(x)]['chosen'])][:100]
        pairs=[dict(**known[k],**ready[k],split='train' if known[k]['round'] else 'valid') for k in keys]
        verify(pairs)
        # Canonical key order ensures stable hashes after JSON round trips.
        pairs=json.loads(json.dumps(pairs,sort_keys=True))
        digest=sha(pairs)
        if stored and stored[1]!=digest:raise ValueError('偏好对版本漂移')
        if not stored:q.execute("INSERT INTO dpo_manifest VALUES('screened1',%s,%s)",(json.dumps(keys),digest))
        c.commit()
    print('release',digest,Counter(x['category'] for x in pairs[20:]),flush=True)
    return pairs

if __name__=='__main__':
    db=Store()
    tables(db)
    data=freeze(db)
    if '--generate' in sys.argv:collect(db,client(sys.stdin.readline().strip()),data)
    pairs=release(db,data)
    if '--train' in sys.argv:
        subprocess.run([str(ROOT/'.qlora/Scripts/python.exe'),'-u','-X','utf8','-m','backend.dpo_gpu'],
                       input=json.dumps(pairs).encode(),cwd=ROOT,check=True)
