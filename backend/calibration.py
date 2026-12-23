"""用独立最小对检查训练评分器，保持网页测试标准不变。"""
import json,sys
from .semantic_pairs import CALIBRATION,HOLDOUT,examples,validate
from .grpo_reward import SYSTEM,Store,source,score,primary,client,sha
from .focus import read_focus

def calibrated_prompt():
    anchors='\n'.join(f"{x['tag']}｜原句 {x['original']}｜可接受 {x['good']}｜关键错误 {x['bad']}"
                     for x in examples(CALIBRATION))
    return SYSTEM['grpo']+"""
先判原意再判语言。对照当前原句，分别看谁在做、给谁、做什么、结果、时间、地点、范围、数量、确定性。
凡关键事实不等价，faith 必须至多 2，即便流畅或数字一样。尤其注意平均变固定、遗漏限制、可能变确定、主客互换、
人物身份泛化、叙述变自述、动作变更、先后颠倒、没证据变成证明没有、边界含不含、方向相反、杜撰原因或具体身份。
诗中合理补足省略可以，不能自行添加“我”替代叙述中的他人。上下句仅用于消歧。参考释义不是标准措辞；
保留原意的同义、换序、简洁口语均给 4，保留难词只影响 read，不因此扣 faith。轻微语气差异可给 3。
下面是评分尺度示例，不要把示例中的任何事实带入待评句子，只返回用户样本对应的 JSON。
"""+anchors

SYSTEM['grpo_semantic']=calibrated_prompt()

def calibrated(ask):
    return lambda stage,data:ask('grpo_semantic' if stage=='grpo' else stage,data)

def summary(values):
    if len(values)%2 or not values:raise ValueError('评估数量损坏')
    if any(type(j.get('faith'))!=int or not 0<=j['faith']<=4 for _,j in values):raise ValueError('无语义评分')
    good,bad=values[::2],values[1::2]
    return dict(pairs=len(good),missed=sum(j['faith']>2 for _,j in bad),
        rejected=sum(j['faith']<=2 for _,j in good),
        ranked=sum(a[0]>b[0] for a,b in zip(good,bad,strict=True)),
        correct=sum(a[1]['faith']>2>=b[1]['faith'] for a,b in zip(good,bad,strict=True)))

def accept(old,new):
    return (old['pairs']==new['pairs']==24 and new['missed']<=min(old['missed'],2)
            and new['rejected']<=min(old['rejected'],1) and new['ranked']>=max(23,old['ranked']))

def benchmark(db,ask=None,verbose=False):
    prev=source(db)[3]
    lib=primary(db)
    dev,held=validate(prev+read_focus(db,prev,lib))
    key=sha(['semantic-v1',SYSTEM['grpo'],SYSTEM['grpo_semantic'],held,sorted(lib)])
    result={}
    for stage,j in [('dev_base',0),('dev_new',0),('held_base',1),('held_new',1)]:
        rows=(dev,held)[j]
        pairs=[(x,x[k]) for x in rows for k in ('good','bad')]
        with db.connect() as c,c.cursor() as q:
            q.execute('SELECT payload FROM grpo_record WHERE run_id=%s AND stage=%s AND batch_id=0',(key,stage))
            cached=q.fetchone()
        if not cached:
            if not ask:raise ValueError('缺少真实校准结果')
            values=score(pairs,calibrated(ask) if stage.endswith('new') else ask,lib)
            payload=dict(examples=rows,scores=values)
            with db.connect() as c,c.cursor() as q:
                q.execute('INSERT INTO grpo_record VALUES(%s,%s,0,%s)',(key,stage,json.dumps(payload,ensure_ascii=False)))
                c.commit()
        else:payload=json.loads(cached[0])
        values=payload['scores']
        if payload['examples']!=rows or len(values)!=len(pairs):raise ValueError('样本不符')
        from .grpo_reward import reward
        for (x,y),(value,v) in zip(pairs,values,strict=True):
            if reward(x,y,v,lib)!=value:raise ValueError('校准分数不符')
        result[stage]=summary(values)
        if verbose:
            print(stage,result[stage],flush=True)
            for i,((x,y),(v,d)) in enumerate(zip(pairs,values)):
                if (i%2==0)!=(d['faith']>2):print('error',i//2+1,x['tag'],y,d['faith'],d.get('issue',''))
    if not accept(result['held_base'],result['held_new']):raise ValueError('独立检查未达标')
    return dict(key=key,**result)

def held_cases(db,report):
    """复核后才把独立检查展示在网页，评审请求中没有正反标签。"""
    rows=examples(HOLDOUT)
    cases=[{k:x[k] for k in ('tag','original','good','bad')} for x in rows]
    with db.connect() as c,c.cursor() as q:
        for stage in ('held_base','held_new'):
            q.execute('SELECT payload FROM grpo_record WHERE run_id=%s AND stage=%s AND batch_id=0',(report['key'],stage))
            value=json.loads(q.fetchone()[0])
            if value['examples']!=rows or summary(value['scores'])!=report[stage]:
                raise ValueError('校准摘要与逐项记录不符')
            for i,r in enumerate(cases):
                r[stage]=[v['faith'] for _,v in value['scores'][2*i:2*i+2]]
    return cases

if __name__=='__main__':
    print(benchmark(Store(),client(sys.stdin.readline().strip()) if '--judge' in sys.argv else None,True))
