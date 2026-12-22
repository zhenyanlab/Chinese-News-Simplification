"""GRPO 在线奖励。训练评分使用参考答案辅助核对，测试评审不提供参考答案。"""
import json,random,re,sys,time
from concurrent.futures import ThreadPoolExecutor
from .core import SYSTEM,client,ordered
from .report_metrics import norm,measure
from .process_format import sha,parse,ROOT,INSTRUCTION
from .primary_lex import read
from .experiments import load,catalog
from .db import Store

SYSTEM['grpo']='''给小学六年级中文简化候选逐条打分，只评当前句。以原句为准，参考答案仅用于辅助消歧，不能要求照抄。逐项对照主体、对象、方位、时间地点、适用人群、语气、否定、比较、数字单位、条件、因果和结果。古诗可补足合理省略，不能丢失主要意象、张冠李戴、增加动作或把前后句翻进来。不得凭空引入新信息。逐个独立判断。
faith 为0至4整数，4准确，3仅有轻微措辞偏差，2关键遗漏或歧义，1或0为改错、添事实或串句。read 为0至4整数，口语自然、简洁易懂给4，保留晦涩原句、重复赘述、生硬别扭或乱加专名扣分。按原编号和顺序返回 JSON {"rows":[{"id":1,"faith":4,"read":3,"issue":""}]}，faith低于4时简述最重要的错误，不超过22字。'''

def source(db):
    with db.connect() as c,c.cursor() as q:
        vs={x['version']:x for x in catalog(q)}
        digest=vs[100]['digest']
        cfg,groups=load(q,digest)
        q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(digest,))
        pairs=[json.loads(r[0]) for r in q.fetchall()]
    pairs=json.loads(json.dumps(pairs,sort_keys=True))
    if sha(pairs)!=cfg['data_sha'] or [x['split'] for x in pairs]!=['valid']*20+['train']*100:
        raise ValueError('样本不匹配')
    if sha(INSTRUCTION)!=cfg['models']['sft']['prompt_sha']:raise ValueError('提示不匹配')
    return vs,cfg,groups,pairs

def hard_error(x,y):
    if not isinstance(y,str) or not y.strip() or parse(y)!=(y,'','仅改写') or not re.search('[一-鿿]',y):return '格式'
    nums=lambda s:sorted(re.findall(r'\d+(?:\.\d+)?[%％]?',s))
    if nums(x['original'])!=nums(y):return '数字'
    if '[' in re.sub(r'\[[^\[\]]+\]','',y) or y.count('[')!=y.count(']'):return '专名格式'
    if any(w not in x['original'] for w in re.findall(r'\[([^\[\]]+)\]',y)):return '新增专名'
    return ''

def reward(x,y,v,lib):
    if hard_error(x,y):return -1.
    if not all(type(v.get(k))==int and 0<=v[k]<=4 for k in ('faith','read')):raise ValueError('奖励异常')
    if v['faith']<=2:return -1.+.1*v['faith']
    m=measure(y,lib)
    n=measure(x['original'],lib)['total']
    # 固定原句分母，重复添加简单词不抬分，超过优选答案长度才有额外成本。
    vocab=max(0.,1.-(m['total']-m['inside'])/max(n,6))
    excess=max(0,len(norm(y))-len(norm(x['chosen'])))/max(6,len(norm(x['chosen'])))
    return round(.48*(v['faith']-2)/2+.22*v['read']/4+.30*vocab-.20*min(1.,excess),6)

def score(entries,ask,lib):
    unique={}
    for x,y in entries:
        if not hard_error(x,y):unique[(x['original'],y)]=x
    keys=list(unique)
    random.Random(314).shuffle(keys)
    def submit(batch):
        tasks=[]
        for j,k in enumerate(batch,1):
            x=unique[k];a=x['lines'];i=x['sentence']-1
            tasks.append(dict(id=j,前句=a[i-1] if i else '',原句=a[i],后句=a[i+1] if i+1<len(a) else '',
                              参考=x['chosen'],候选=k[1]))
        for attempt in range(3):
            try:
                vs=ordered(ask('grpo',dict(样本=tasks)),tasks,'GRPO')
                return {k:(reward(unique[k],k[1],v,lib),v) for k,v in zip(batch,vs,strict=True)}
            except (RuntimeError,ValueError):
                if attempt==2:raise
                time.sleep(1+attempt)
    verdicts={}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for r in pool.map(submit,[keys[i:i+6] for i in range(0,len(keys),6)]):verdicts.update(r)
    return [verdicts.get((x['original'],y),(-1.,dict(issue=hard_error(x,y)))) for x,y in entries]

def primary(db):return {w:(1,) for w,lv in read(db).items() if min(lv)<=3}
def calibrate(pairs,ask,lib):
    held=[x for x in pairs[:20] if x['kind']=='fact']
    scored=score([(x,x[k]) for x in held for k in ('chosen','rejected')],ask,lib)
    wins=sum(a[0]>b[0] for a,b in zip(scored[::2],scored[1::2]))
    print('preflight',wins,len(held),[(round(a[0],2),round(b[0],2)) for a,b in zip(scored[::2],scored[1::2])],flush=True)
    if len(held)!=10 or wins<8:raise ValueError('语义反例区分不足')
    return scored

if __name__=='__main__':
    db=Store()
    calibrate(source(db)[3],client(sys.stdin.readline().strip()),primary(db))
