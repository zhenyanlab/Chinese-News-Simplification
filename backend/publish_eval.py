"""逐句对照。自动识别词位，只替换各位置排第一的候选，原始分数和错误保留。"""
import argparse
from .eval_run import source,execute,EDITION,Store
from .experiments import load,store_snapshot
from .reports import signature
from .report_metrics import analyse,norm
from .core import validate

# 对实际输出做定性复核。按原词与候选精确关联，只在预测完成后展示，不参与推理或命中计数。
NOTES={
  5:('心中','“心忧”表达担心炭价低，“心中”丢失了担忧的意思。'),
  10:('骂牛','“叱牛”是吆喝驱赶牛，“骂牛”改变了动作。'),
  12:('换炭直','“充”表示抵作炭钱，“换炭直”未表明抵偿关系。'),
  18:('恢复运转','这里问的是恢复运营的时间，“运转”容易被理解为机器运行。'),
  23:('渗水','屋顶漏水的具体方式不明，“渗水”限定了漏水方式。'),
  30:('靠港','“靠岸”不一定是进入港口，替换缩小了范围。'),
  38:('仍旧的三个','“原有的”修饰站点，“仍旧的”在这里搭配不自然。'),
  42:('办理退钱','“办理退钱”搭配生硬，可直接说“在网上退钱”。'),
  44:('修完后','修完不一定修好，原文要求达到修好的状态。'),
  46:('此次看病','“义诊”包含免费诊疗的意思，“看病”丢失了这一信息。'),
  49:('喷灌','滴灌与喷灌是不同的灌溉方式，替换改变了事实。'),
  68:('分组离开','分批强调先后次序，分组不一定分时离开。'),
  70:('望边','“看道边”分词有误，改后没有说清李树在路边。'),
  78:('欣然起身','“起行”包含出发的动作，“起身”只说站起。'),
  79:('念无人','原意是想到没有一起游乐的人，改后丢失了目的。'),
  80:('共与','“相与”在此指一起，“共与”不自然。'),
  87:('回景','“返景”在此指夕阳返照的光，“回景”没有解释清楚。'),
  92:('此物最想念','把红豆寄托思念的含义改成了物品在想念。')
}

def arm(src,targets,output,code,lib):
    s=src
    spans=output['rows'] if code=='K' else [r for r in output['rows'] if r['origin']=='词典']
    swaps=[]
    for r in reversed(spans):
        if not r['choices']:continue
        w=r['choices'][0]['word']
        s=s[:r['start']]+w+s[r['end']:]
        swaps.append([r['old'],w])
    if validate(src,s,[]):raise ValueError('数字或专名保护失败')
    parts,metrics=analyse(code,s,src,lib)
    matched=[]
    for old,choices in targets.items():
        if len(old)>1 and old in norm(s):continue
        hit=next((w for w in choices if norm(w) in norm(s) and norm(w) not in norm(src)),None)
        if hit:matched.append([old,hit])
    return dict(code=code,parts=parts,metrics=metrics,matched=matched,swaps=list(reversed(swaps)))

def render(items,runs,lib):
    lex={w:(1,) for w in lib}
    groups=[]
    for x,out in zip(items,runs,strict=True):
        src=x['source']
        if src!=out['text'] or out['domain']!=('新闻' if x['kind']=='新闻' else '古诗文'):
            raise ValueError('推理原文或题材错位')
        cursor=0
        for r in out['rows']:
            a,b=r['start'],r['end']
            if not cursor<=a<b<=len(src) or src[a:b]!=r['old'] or r['origin'] not in ('词典','本地 Qwen'):
                raise ValueError('替换索引错误')
            cursor=b
            if any(c['word'] not in r['pool'] or not -1.001<=c['score']<=1.001 for c in r['choices']):
                raise ValueError('候选缺少依据')
        if out['generated']!=sum(r['origin']=='本地 Qwen' for r in out['rows']) or out['calls']!=int(bool(out['generated'])):
            raise ValueError('调用统计错误')
        parts,_=analyse('A',src,src,lex)
        rows=[dict(code='A',parts=parts,metrics=None)]
        for code in ('D','K'):
            rows.append(arm(src,x['ref'],out,code,lex))
        if x['id'] in NOTES:
            phrase,note=NOTES[x['id']]
            for r in rows[1:]:
                if phrase in ''.join(w for w,_ in r['parts']):r['note']=note
        rows[-1].update(calls=out['calls'],generated=out['generated'],steps=out['rows'])
        groups.append(dict(**{k:v for k,v in x.items() if k!='source'},rows=rows))
    return groups

def summary(groups):
    def aggregate(subset):
        results={}
        for i in (1,2):
            rows=[g['rows'][i] for g in subset]
            results[rows[0]['code']]=dict(coverage=round(sum(r['metrics']['coverage'] for r in rows)/len(rows),2),
                hits=sum(len(r['matched']) for r in rows),changed=sum(bool(r['swaps']) for r in rows))
        return dict(size=len(subset),notes=sum(any(r.get('note') for r in g['rows']) for g in subset),total=sum(len(g['ref']) for g in subset),calls=sum(g['rows'][2]['calls'] for g in subset),**results)
    return {**{k:aggregate([g for g in groups if g['kind']==k]) for k in ('新闻','古文','古诗')},
            '原有':aggregate(groups[:36]),'新增':aggregate(groups[36:]),'全部':aggregate(groups)}

def publish(db,digest,items,runs,lib,version=109,expected=None):
    if not 109<=version<=999999 or len(items)!=100:raise ValueError('独立评测集版本或数量错误')
    groups=render(items,runs,lib)
    stats=summary(groups)
    cfg=dict(models={},demand_report=dict(layout='demand100',base_digest=digest,manifest=signature(items),
         engine=EDITION,lib_sha=signature(sorted(lib)),stats=stats))
    key=signature([cfg,groups])
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT run_sha FROM experiment_version WHERE version=108 FOR UPDATE')
        if q.fetchone()!=(digest,):raise ValueError('来源已更新')
        from .eval_cases import cases
        if cases(load(q,digest)[1])!=items:raise ValueError('清单与评测输入不符')
        q.execute('SELECT run_sha FROM experiment_version WHERE version=%s FOR UPDATE',(version,))
        old=q.fetchone()
        if old and load(q,old[0])[0].get('demand_report',{}).get('layout')!='demand100':raise ValueError('目标属于其他实验')
        generation=store_snapshot(q,version,key,cfg,[],groups,expected)
        c.commit()
    print('published',version,key,generation,stats)
    return key

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--version',type=int,default=109)
    p.add_argument('--replace-generation',type=int)
    a=p.parse_args()
    db=Store()
    digest,items,lib,runs=execute(db)
    publish(db,digest,items,runs,lib,a.version,a.replace_generation)
