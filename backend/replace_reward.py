"""在 101 奖励上独立检查词义对应。没有可核实的替换就不给额外奖励。"""
import re,random,time
from concurrent.futures import ThreadPoolExecutor
from .core import SYSTEM,ordered
from .grpo_reward import hard_error,score,reward
from .report_metrics import word_spans,measure,norm

BONUS=.24
SYSTEM['lex_align']='''逐行检查汉语简化的词义对齐。只找确实在候选句中用更简单的常用词同义替换原句所列词的例子。先逐项核对人物、范围、时间、否定、因果、条件、语气和动作。候选若改错、漏掉事实、添加无依据内容或串入别句，ok=false、swaps=[]。不能把删除、仅变语序、分词不同、专名、数量、虚词凑数、原样保留或追加解释当作替换。不要求一定有替换。from必须原样取所列单个词，to只取候选中与该词对应的最短完整连续片段，禁止摘出不完整片段。若需结合旁边词才能表达原意可用完整短语。输出 JSON {"rows":[{"id":1,"ok":true,"swaps":[{"from":"尚未","to":"还没有"}]}]}，按输入编号和顺序返回，不能复制示例。'''

def eligible(x,lib):
    protected='|'.join(re.findall(r'\[([^\[\]]+)\]',x['chosen']+x['original']))
    return list(dict.fromkeys(w for w in measure(x['original'],lib)['unknown'] if w not in protected))

def replacements(x,y,alignment,lib):
    if not alignment.get('ok') or hard_error(x,y) or norm(x['original'])==norm(y):return []
    text=y.replace('[','').replace(']','')
    source=x['original'].replace('[','').replace(']','')
    named='|'.join(re.findall(r'\[([^\[\]]+)\]',y))
    allowed=set(eligible(x,lib))
    spans={a:(b,w) for w,a,b in word_spans(text)}
    used=set()
    accepted=[]
    for pair in alignment['swaps']:
        old,new=pair['from'],pair['to']
        if old not in allowed or old in text or new in source or new in named:continue
        if not re.fullmatch('[一-鿿]{1,14}',new) or new in {'的','了','和','也','在','地','得','就','着','又','是','把','有'}:continue
        for match in re.finditer(new,text):
            start,end=match.span()
            if used.intersection(range(start,end)):continue
            cursor=start
            while cursor<end and cursor in spans and spans[cursor][1] in lib:
                cursor=spans[cursor][0]
            if cursor==end:
                used.update(range(start,end))
                accepted.append([old,new])
                allowed.remove(old)
                break
    return accepted

def validate(v):
    if type(v.get('ok'))!=bool or not isinstance(v.get('swaps'),list):raise ValueError('词义对齐返回格式不完整')
    if any(not isinstance(p,dict) or not all(isinstance(p.get(k),str) and p[k] for k in ('from','to')) for p in v['swaps']):
        raise ValueError('词义对齐缺词')
    return dict(ok=v['ok'],swaps=v['swaps'])

def align(entries,ask,lib):
    unique={}
    for x,y in entries:
        a=x['original']
        if hard_error(x,y) or norm(a)==norm(y):continue
        candidates=[w for w in eligible(x,lib) if w not in y.replace('[','').replace(']','')]
        if candidates:unique[(a,y)]=dict(原句=a,候选=y,所列词=candidates)
    keys=list(unique)
    random.Random(314).shuffle(keys)
    def submit(batch):
        tasks=[dict(id=i,**unique[k]) for i,k in enumerate(batch,1)]
        for attempt in range(3):
            try:
                rows=ordered(ask('lex_align',dict(样本=tasks)),tasks,'替换')
                return {key:validate(v) for key,v in zip(batch,rows,strict=True)}
            except (ValueError,RuntimeError):
                if attempt==2:raise
                time.sleep(attempt+1)
    out={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(submit,[keys[i:i+6] for i in range(0,len(keys),6)]):out.update(batch)
    return [out.get((x['original'],y),dict(ok=False,swaps=[])) for x,y in entries]

def extra(x,y,judgement,mapping,lib):
    if judgement.get('faith',0)<3 or judgement.get('read',0)<3 or not mapping['ok']:return [],0.
    accepted=replacements(x,y,mapping,lib)
    if not accepted:return [],0.
    # 一个原词最多记一次。不改变 101 原始奖励和硬性否决。
    return accepted,round(BONUS*len(accepted)/len(eligible(x,lib)),6)

def augmented(entries,ask,lib):
    with ThreadPoolExecutor(max_workers=2) as pool:
        future=pool.submit(align,entries,ask,lib)
        base=score(entries,ask,lib)
        mappings=future.result()
    result=[]
    for (x,y),(value,v),mapping in zip(entries,base,mappings,strict=True):
        swaps,bonus=extra(x,y,v,mapping,lib)
        result.append((round(value+bonus,6),dict(v,alignment=mapping,swaps=swaps,bonus=bonus,base=value)))
    return result

def preflight(ask,lib):
    x=dict(original='学生尚未离场。',chosen='学生还没有离开。',lines=['学生尚未离场。'],sentence=1)
    cases=['学生还没有离开。','学生尚未离场。','学生已经离开。','学生还没有。','学生尚未离场，今天天气很好。','学生离开了。']
    results=augmented([(x,s) for s in cases],ask,lib)
    for y,(r,v) in zip(cases,results):print(y,r,v['swaps'],v['bonus'],flush=True)
    if results[0][1]['bonus']<=0 or results[0][0]<=results[1][0] or any(v['bonus'] for _,v in results[1:]):
        raise ValueError('替换奖励预检未通过')
    return [list(t) for t in results]

if __name__=='__main__':
    from .grpo_reward import client,primary,Store,sys
    preflight(client(sys.stdin.readline().strip()),primary(Store()))
