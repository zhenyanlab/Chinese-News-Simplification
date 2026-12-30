"""为 I 组准备上下文候选。调用只含原句、词性、位置和题材。"""
import json,re
from .reports import signature
from .fetch_qlora import REVS
from pathlib import Path
import subprocess
from .h_news import NEG,quoted
from .nlp_h import LOCK

PROMPT="""你是中文同义表达词典编者。每项只为 old 给出在这句话内、适合小学六年级的直接替换词或短语，不输出改写后的句子。
按上下文消歧，start 为从零起的字符位置。pos 是自动分析的词性，可能不准确。保持句中的角色、动作对象、否定、程度、时态、因果、数量、条件、专名和前后词搭配。
只换标明的部分，不得重复相邻词。保留原意比凑够数量重要。不要把特指变成泛指，不删主体，不把不确定改成确定。若原词很容易、属于专名、词界很可能错误或没有合适的替换，返回空列表。
给出最多5个不重复、不同于原词的简短候选，优先最常用和自然的。每个只含1至8个汉字。词义用简短短语标注，不输出解释过程。只输出一个 JSON 对象，不要代码块。格式为 {"sense":"语境中的含义","words":["候选词"]}。"""
MODEL,REV=REVS['4b']
PROMPT_SHA=signature([MODEL,REV,'NF4-greedy-v1',PROMPT])
WORD=re.compile('[一-鿿]{1,8}')
def targets(t):
    s=t['source']
    news=t.get('engine')=='news'
    spans=quoted(s)
    plans=[]
    def add(a,b,pos,extra):
        old=s[a:b]
        if not WORD.fullmatch(old) or old in LOCK or any(a<y and x<b for x,y in spans):return
        if any(x['locked'] and x['start']<b and a<x['end'] and
               not (old in NEG and x['word']=='未' or old=='这一' and x['word']=='一') for x in t['tokens']):return
        info=dict(sentence=s,start=a,old=old,pos=pos,domain='现代新闻' if news else '古诗文')
        plans.append(dict(start=a,end=b,old=old,pos=pos,extra=extra,
                          key=signature([PROMPT_SHA,info]),info=info))
    # 沿用 H 可编辑的短语边界，仅在无词条的空位补查未收录的完整实词。
    for r in t['steps']:
        if r['choices']:add(r['start'],r['end'],r['pos'],False)
    for x in t['tokens']:
        if x['inside'] or x['pos'] not in ('n','v','a','i','z','d') or len(x['word'])<2:continue
        if any(x['start']<r['end'] and r['start']<x['end'] for r in t['steps']):continue
        add(x['start'],x['end'],x['pos'],True)
    return sorted(plans,key=lambda r:r['start'])

def clean(item,answer):
    if not isinstance(answer,dict) or not isinstance(answer.get('words'),list) or len(answer['words'])>5:
        raise ValueError('候选数据结构异常')
    sense=answer.get('sense')
    if not isinstance(sense,str) or not 0<len(sense.strip())<=60:raise ValueError('词义缺失')
    accepted=[]
    for w in answer['words']:
        if not isinstance(w,str):raise ValueError('候选类型错误')
        w=w.strip()
        if WORD.fullmatch(w) and w not in (item['old'],item['sentence']) and w not in accepted:
            accepted.append(w)
    if any(w.strip()!=item['old'] for w in answer['words']) and not accepted:raise ValueError('候选全部不合规')
    return dict(sense=sense.strip(),words=accepted)

def local(items):
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.check_output([str(root/'.qlora/Scripts/python.exe'),'-X','utf8','-m','backend.i_qwen'],
            cwd=root,input=json.dumps(dict(prompt=PROMPT,items=items)).encode(),timeout=900)
    return json.loads(raw)

def pack(db,plans,offline=False,ask=None):
    jobs={r['key']:r['info'] for plan in plans for r in plan}
    out={}
    calls=0
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS i_qwen_candidate (
          cache_key CHAR(64) PRIMARY KEY, item JSON NOT NULL, result JSON NOT NULL,
          prompt_sha CHAR(64) NOT NULL, checksum CHAR(64) NOT NULL,
          created TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB""")
        c.commit()
        q.execute("SELECT GET_LOCK('news_i_qwen_candidate_v1',120)")
        if q.fetchone()!=(1,):raise RuntimeError('候选词库繁忙，请稍后重试')
        try:
            for k,x in jobs.items():
                q.execute('SELECT item,result,prompt_sha,checksum FROM i_qwen_candidate WHERE cache_key=%s',(k,))
                rec=q.fetchone()
                if rec:
                    item,r=json.loads(rec[0]),json.loads(rec[1])
                    if item!=x or rec[2]!=PROMPT_SHA or signature([k,r])!=rec[3] or clean(item,r)!=r:
                        raise ValueError('缓存校验失败')
                    out[k]=r
            missing=[k for k in jobs if k not in out]
            if missing and offline:raise ValueError(f'离线词库缺少 {len(missing)} 项，不请求模型')
            if missing:
                calls=1
                answers=(ask or local)([jobs[k] for k in missing])
                if not isinstance(answers,list) or len(answers)!=len(missing):raise ValueError('本地生成数量不符')
                values=[clean(jobs[k],a) for k,a in zip(missing,answers,strict=True)]
                for k,r in zip(missing,values,strict=True):
                    q.execute('INSERT INTO i_qwen_candidate(cache_key,item,result,prompt_sha,checksum) VALUES(%s,%s,%s,%s,%s)',
                       (k,json.dumps(jobs[k],ensure_ascii=False),json.dumps(r,ensure_ascii=False),PROMPT_SHA,signature([k,r])))
                    out[k]=r
                c.commit()
        finally:
            q.execute("SELECT RELEASE_LOCK('news_i_qwen_candidate_v1')")
            q.fetchone()
    print('cache hits',len(jobs)-len(missing),'new',len(missing),'local runs',calls,flush=True)
    return out
