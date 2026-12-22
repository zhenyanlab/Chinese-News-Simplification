"""冻结同源 100/20 对。构造带已知错误的反例，配平长度方向。"""
import sys,random,json,subprocess,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from .core import SYSTEM,client,ordered,ROOT
from .cycle_data import freeze,Store
from .dpo_data import release,verify,ok,uid,norm,sha
from .report_metrics import norm as clean

SYSTEM['negative']='''构建中文简化偏好训练集。每行给出原句和已选好的正例，生成一个读起来通顺但含一处关键语义错误的反例。只改正例的一处动作、主体、否定、范围、因果、时序或条件，不改变数字、单位和方括号内的字。不得添无关尾巴，不要出现“错误”“改写”等标签。指定长短是相对正例按去标点字符数，短则少1到4字，长则多1到4字。若正例本身有实质错误请返回空反例并说明。逐行返回 JSON {"rows":[{"id":1,"negative":"反例","why":"哪项事实出错"}]}。'''

def build(db,ask):
    original=release(db,freeze(db))
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS controlled_pair (
             sample CHAR(64) PRIMARY KEY, payload JSON NOT NULL)""")
        q.execute("SELECT sample,payload FROM controlled_pair")
        saved={k:json.loads(v) for k,v in q.fetchall()}
        c.commit()
    def delta(x,t):return len(clean(t))-len(clean(x['chosen']))
    def payload(x,b,why):
        return dict(chosen=x['chosen'],rejected=b,reason=why,kind='fact')
    def pack():
        return [{**x,**saved[uid(x)]} for x in original]
    def check():
        data=pack()
        verify(data)
        for part in (data[:20],data[20:]):
            print(len(part),Counter(x['kind'] for x in part),Counter((d>0)-(d<0) for x in part for d in [delta(x,x['rejected'])]),flush=True)
        return data
    if all(uid(x) in saved for x in original):return check()
    # 先在各集合选取相近长度的自然反例。缺少的方向用事实反例补齐。
    rng=random.Random(814)
    tasks=[]
    for split in (original[:20],original[20:]):
        limit=len(split)//2
        counts=Counter()
        for x in split:
            k=uid(x)
            if k in saved:
                counts[delta(x,saved[k]['rejected'])>0]+=1
        for x in sorted(split,key=lambda x:abs(delta(x,x['rejected']))):
            k=uid(x)
            if k in saved:continue
            d=delta(x,x['rejected'])
            if 0<abs(d)<=4 and counts[d>0]<len(split)//4:
                saved[k]=dict(chosen=x['chosen'],rejected=x['rejected'],reason=x['reason'],kind='style')
                counts[d>0]+=1
        directions=[b for b in [False,True] for _ in range(limit-counts[b])]
        rng.shuffle(directions)
        tasks.extend(zip([x for x in split if uid(x) not in saved],directions,strict=True))
    def store():
        with db.connect() as c,c.cursor() as q:
            if saved:q.executemany('INSERT IGNORE INTO controlled_pair VALUES(%s,%s)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in saved.items()])
            c.commit()
    store()
    for attempt in range(4):
        pending=[t for t in tasks if uid(t[0]) not in saved]
        if not pending:break
        def submit(batch):
            request=[dict(id=i,原句=x['original'],正例=x['chosen'],长短='长' if longer else '短',轮次=attempt+1) for i,(x,longer) in enumerate(batch,1)]
            rows=ordered(ask('negative',dict(样本=request)),request,'反例')
            out={}
            for (x,longer),r in zip(batch,rows,strict=True):
                b=r.get('negative')
                if not ok(x,b) or not r.get('why') or norm(b) in (norm(x['chosen']),norm(x['original'])):continue
                d=delta(x,b)
                if (d>0)==longer and 1<=abs(d)<=5:out[uid(x)]=payload(x,b,r['why'])
            return out
        with ThreadPoolExecutor(max_workers=5) as ex:
            for out in ex.map(submit,[pending[i:i+5] for i in range(0,len(pending),5)]):saved.update(out)
        store()
        print('ready',len(saved),flush=True)
    if any(uid(x) not in saved for x in original):
        for x,b in tasks:
            if uid(x) not in saved:print(uid(x),b,x['original'],x['chosen'],flush=True)
        raise ValueError('反例不完整')
    return check()

if __name__=='__main__':
    pairs=build(Store(),client(sys.stdin.readline().strip()) if '--generate' in sys.argv else None)
    if '--train' in sys.argv:
        db=Store()
        for s in (pairs[:20],pairs[20:]):
            assert sum(len(clean(x['chosen']))>len(clean(x['rejected'])) for x in s)==len(s)//2
            assert all(len(clean(x['chosen']))!=len(clean(x['rejected'])) for x in s)
        for objective in ['sft','dpo']:
            with db.connect() as c,c.cursor() as q:
                q.execute('CREATE TABLE IF NOT EXISTS control_output (objective VARCHAR(12) PRIMARY KEY,payload JSON NOT NULL)')
                q.execute('SELECT payload FROM control_output WHERE objective=%s',(objective,))
                old=q.fetchone()
                c.commit()
            raw=json.dumps(pairs,sort_keys=True).encode()
            if old:
                assert json.loads(old[0])['meta']['data_sha']==sha(json.loads(raw))
                continue
            with subprocess.Popen([str(ROOT/'.qlora/Scripts/python.exe'),'-u','-X','utf8','-m','backend.control_gpu',objective],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=ROOT) as p:
                p.stdin.write(raw);p.stdin.close()
                output=None
                for line in p.stdout:
                    if line.startswith(b'RESULT '):output=json.loads(line[7:])
                    else:print(line.decode().strip(),flush=True)
                if p.wait() or not output or len(output['raw'])!=36:raise RuntimeError('未完成评测')
            with db.connect() as c,c.cursor() as q:
                q.execute('INSERT INTO control_output VALUES(%s,%s)',(objective,json.dumps(output,ensure_ascii=False)))
                c.commit()
            print(objective,'saved 36',flush=True)
