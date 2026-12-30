"""独立 H 基线。只接收原句与小学词形，不读取教师答案、评分卡或实验编号。"""
import json,os,re,sys,subprocess
from pathlib import Path
from functools import lru_cache

# 词或短语、起始词性、可选说法。人工编写的小型词典，不按句号或篇目匹配。
LEXICON="""购置 v 买 购买
购入 v 买 购买
医师 n 医生
前往 v 去 到
举行 v 举办
陆续 d 先后
近日 nt 最近
离场 v 离开
共计 v 一共
增至 v 增加到
目前 nt 现在
此前 nt 这之前 以前
无需 vd 不用 不必
未能 dv 没能
无法 vd 不能 没法
故障 n 毛病
如若 c 如果
若 c 如果 假如
因 p 因为
由于 pc 因为
仅 d 只 仅仅
仍 d 还是 仍然
尚未 d 还没 还没有
何时 r 什么时候
何处 r 哪里 哪儿
是否 vd 是不是 要不要
校方 n 学校
该校 nr 这所学校
校内 nl 学校里
教室内 n 教室里
余下 v 剩下
完毕 v 完
表示 v 说
指出 v 说
新增 v 新增加 新加
需 v 需要 要
区域 n 地方
到场 v 来到现场
未到场 d 没有来 没来
准许 v 允许 同意
启用 v 开始使用
现已 d 现在已经
终止 v 结束 停止
中止 v 暂停 停止
持续 v 一直
降雨 nv 下雨
引发 v 引起 造成
故里 n 家乡
翁 n 老人 老爷爷
老者 n 老人 老人家
舟人 n 船夫
携 v 带着 带
欲 dv 想 想要
昨日 nt 昨天
今朝 nt 今天
昔日 nt 过去
归来 v 回来
举头 vn 抬头 抬起头
思 v 想念 思念
泪 n 眼泪
遍身 n 全身 浑身
罗绮 n 绸缎
尘灰 n 灰尘
伐薪 v 砍柴 打柴
伐木 v 砍树
两鬓 n 两边的鬓角
夜来 nt 夜里 昨夜
晓 vn 天亮 清早
饥 an 饿
敕 n 皇帝的命令
歇 v 休息
曰 v 说
稚子 n 孩子
吾 r 我
汝 r 你
入 v 进 进入"""
LEX={a:(({p} if p in ('nt','nl') else set(p)),[w for w in words if w!=a]) for a,p,*words in (s.split() for s in LEXICON.splitlines())}
MIN_COS=.50
LOCK={'可能','大概','也许','暂时','不','未','没','没有','如果','只有','除非','至少','最多','必须','使者','未成年人'}
def annotate(texts):
    import torch
    from ltp.nerual import LTP
    from safetensors.torch import load_file
    from transformers import AutoTokenizer
    from .fetch_nlp import ROOT
    torch.set_num_threads(4)
    path=ROOT/'LTP'/'small'
    net=LTP(config=json.loads((path/'config.json').read_text('utf8')))
    net.tokenizer=AutoTokenizer.from_pretrained(str(path),config=net.model.backbone.config,local_files_only=True)
    state=load_file(path/'model.safetensors')
    # 新版 Transformers 在模型初始化时创建位置索引，不再把它作为可保存参数。
    ids=state.pop('backbone.embeddings.position_ids',None)
    if ids is not None and not torch.equal(ids,net.model.backbone.embeddings.position_ids):
        raise ValueError('LTP 位置索引不符')
    net.load_state_dict(state,strict=True)
    net.eval()
    with torch.inference_mode():
        out=net.pipeline(texts,tasks=['cws','pos','dep','ner'])
    result=[]
    for text,words,tags,entities,dep in zip(texts,out.cws,out.pos,out.ner,out.dep,strict=True):
        named={k for _,_,start,end in entities for k in range(start,end+1)}
        tokens=[]
        cursor=0
        for i,(w,p,head,rel) in enumerate(zip(words,tags,dep['head'],dep['label'],strict=True)):
            start=text.index(w,cursor)
            cursor=start+len(w)
            locked=i in named or p in ('nh','ni','ns','m','q') or w in LOCK or bool(re.search(r'\d',w))
            tokens.append(dict(word=w,pos=p,head=head,rel=rel,start=start,end=cursor,locked=locked))
        result.append(tokens)
    return result

@lru_cache(maxsize=2048)
def freq(s):
    from wordfreq import zipf_frequency
    return zipf_frequency(s,'zh')

def simple(s,lib):
    # 词形可组合仅用于候选排序，最终报告沿用原有分词口径。
    ends={0}
    for i in range(1,len(s)+1):
        if any(s[j:i] in lib for j in ends):ends.add(i)
    return len(s) in ends

def propose(text,tokens,lib):
    steps=[]
    i=0
    while i<len(tokens):
        t=tokens[i]
        a=t['start']
        for j in range(min(len(tokens),i+4),i,-1):
            b=tokens[j-1]['end']
            old=text[a:b]
            if old in LEX:break
        else:
            i+=1
            continue
        pos,options=LEX[old]
        rule=dict(old=old,start=a,end=b,pos=t['pos'],freq=freq(old),choices=[],chosen=None)
        steps.append(rule)
        span=tokens[i:j]
        i=j
        if any(v['locked'] for v in span):
            rule['why']='保护实体、数字或限定信息'
        elif t['pos'] not in pos:rule['why']='词性与词典不符'
        elif old=='表示' and text[b:b+1] not in ('，','：'):rule['why']='缺少引述标记'
        elif old=='思' and (j>=len(tokens) or tokens[j]['pos'] not in ('n','nh','ns','r')):rule['why']='未确认思念的对象'
        elif old=='入' and (j>=len(tokens) or tokens[j]['pos'] not in ('n','nl','ns')):rule['why']='未确认地点'
        elif old=='晓' and a and text[a-1] not in '。，；':rule['why']='未确认时间含义'
        elif old=='持续' and text[b:b+1] not in ('降','下','增','减','上'):rule['why']='动词搭配不确定'
        elif old=='需' and text[max(0,a-1):a] in ('不','无'):rule['why']='保护否定关系'
        else:
            for new in options:
                if text[b:].startswith(new[-1]) or text[:a].endswith(new[0]):continue
                if old=='是否' and new=='要不要' and not text[:a].endswith(('决定','考虑','讨论')):continue
                rule['choices'].append(dict(word=new,freq=freq(new),simple=simple(new,lib)))
            if not rule['choices']:rule['why']='无合适的候选词'
        rule['inside']=old in lib
    return steps

def choose(step):
    best=None
    for r in step['choices']:
        sim=r['cos']
        gain=r['freq']-step['freq']
        r['score']=round(sim+.055*max(-2,min(2,gain))+.12*r['simple'],4)
        if sim<MIN_COS:r['reject']='相似度低'
        elif not r['simple'] and gain<=0:r['reject']='词频与词库均无优势'
        elif step['inside'] and not r['simple']:r['reject']='保留已有小学词'
        elif best is None or r['score']>best['score']:best=r
    if best:
        step.update(chosen=best['word'],why='通过语境与难度筛选，候选得分最高')
    else:step.setdefault('why','候选未通过筛选')

def syntax(text,tokens,steps):
    def render(a,b):
        s=text[a:b]
        for r in reversed(steps):
            if r['chosen'] and a<=r['start']<r['end']<=b:
                s=s[:r['start']-a]+r['chosen']+s[r['end']-a:]
        return s
    lexical=render(0,len(text))
    # 古汉语句末地点前移。仅匹配独立名词主题、动宾结构、处所词与方位词。
    if len(tokens)>=7 and tokens[-1]['pos']=='wp' and tokens[-2]['word'] in ('中','里'):
        for k,t in enumerate(tokens):
            if t['word']!='，' or k<1 or tokens[k-1]['pos']!='n':continue
            for i in range(k+3,len(tokens)-2):
                if tokens[i]['pos']!='ns' or not all(v['pos'] in ('ns','n') for v in tokens[i:-2]):continue
                middle=tokens[k+1:i]
                if not re.fullmatch(r'(vn)+',''.join(v['pos'] for v in middle)) or not any(v['rel']=='VOB' for v in middle):continue
                a,b=t['start'],tokens[i]['start']
                return lexical,render(0,a)+'在'+text[b:tokens[-2]['start']]+'里'+render(t['end'],b)+tokens[-1]['word'],'S1 · 动宾结构后有地点，前移并补“在…里”'
    # 独立分句各有主谓关系，排除转述、比较和条件结构。
    if not re.search('如果|假如|若|只要|虽然|是否|由于|比|表示|说|称|“|”|「|」|一旦|只有|除非|尽管|因为',text):
        for t in tokens:
            if t['word'] not in ('，','；'):continue
            a=t['start']
            def independent(left,right):
                return any(v['rel']=='SBV' and v['head']>0 and left<=v['start']<right and
                           left<=tokens[v['head']-1]['start']<right for v in tokens)
            if independent(0,a) and independent(a+1,len(text)) and min(a,len(text)-a)>5:
                return lexical,render(0,a)+'。'+render(a+1,len(text)),'S2 · 两侧各有独立主谓结构，分成短句'
    return lexical,lexical,'S0 · 未命中安全拆句或语序调整条件，保留句式'

def run(texts,lib):
    if not texts or any(not s.strip() for s in texts):raise ValueError('缺少原文')
    docs=annotate(texts)
    plans=[propose(s,ts,lib) for s,ts in zip(texts,docs,strict=True)]
    batch=[(s,r['start'],r['end'],c['word']) for s,steps in zip(texts,plans) for r in steps for c in r['choices']]
    exe=Path('.qlora/Scripts/python.exe')
    raw=subprocess.check_output([str(exe),'-X','utf8','-m','backend.h_bert'],input=json.dumps(batch).encode())
    for choice,value in zip((c for steps in plans for r in steps for c in r['choices']),json.loads(raw),strict=True):
        choice['cos']=value
    rows=[]
    for s,tokens,steps in zip(texts,docs,plans,strict=True):
        for r in steps:choose(r)
        lexical,result,rule=syntax(s,tokens,steps)
        if re.findall(r'\d+',s)!=re.findall(r'\d+',result):raise ValueError('数字发生变化')
        for t in tokens:
            t['inside']=t['word'] in lib
        rows.append(dict(source=s,tokens=tokens,steps=steps,lexical=lexical,rule=rule,output=result))
    return rows

if __name__=='__main__':
    os.environ['HF_HUB_OFFLINE']='1'
    data=json.load(sys.stdin)
    json.dump(run(data['texts'],set(data['lib'])),sys.stdout,allow_nan=False)
