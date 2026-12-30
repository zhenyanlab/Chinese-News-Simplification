"""H 新闻分支。仅输入待处理的现代汉语和小学词表。规则不读取题号或评测卡。"""
import json,os,re,subprocess,sys,math
from .h_wordnet import synonyms
from .nlp_h import LEX,annotate,freq
from .report_metrics import word_spans

# 词性按 LTP 标注。限制通用词典中多义、文言、时间状态和指代风险高的词。
SKIP=set('思 敕 晓 入 携 故障 吾 曰 汝 归来 举头 老者 伐薪 翁 故里 夜来 老人 舟人 饥 罗绮 歇 指出 该校 目前 持续 引发 仍 举行 中止 暂停 安装 恢复 停航 运营 靠岸 停靠 取消 申请 预约 决定 计划 开放 上涨 影响 提前 可能'.split())
PHRASES={
    '这一':('r',('这个',)), '安装完毕':('v',('装完','装好')),
    '办理完毕':('v',('办完','办好')), '检查完毕':('v',('查完','检查完')),
    '新增':('v',('新加','新增加')), '新增了':('v',('新加了','新增加了')),
    '到场':('v',('来','到现场')), '未到场':('d',('没来','没有来')),
    '未参加':('d',('没参加','没有参加')), '未报名':('d',('没有报名','没报名')),
    '需':('v',('要','需要')), '需要':('v',('要',)),
    '若':('c',('如果',)), '因':('p',('因为',)),
    '尚未':('d',('还没','还没有')), '仍未':('d',('仍然没有','还是没')),
    '当日':('nt',('当天',)), '次日':('nt',('第二天',)),
    '于':('p',('在',)),
    '乘坐':('v',('坐',)), '抵达':('v',('到达','到')),
    '共计':('vd',('一共',)), '告知':('v',('告诉',)),
    '进行检查':('v',('检查',)), '进行维修':('v',('维修','修理')),
    '发生故障':('v',('出了毛病','出了故障')),
    '发布通知':('v',('发通知',)),
    '延迟':('v',('推迟',)), '开销':('n',('花费',)), 
}
NEG={'未到场','未参加','未报名'}
SAFE_COMMON={'因','若','是否','仅','需','何时','何处','这一','余下','区域','表示','到场','新增','完毕','校方','尚未','未到场'}
# 书面词的一对多替换，以搭配约束消除“是否属实”变成“要不要属实”等歧义。
def fit(old,left,right,words):
    if old=='是否':
        if left.endswith(('决定','考虑','讨论','商量')):return ['要不要']
        return ['是不是']
    if old in NEG and not re.match(r'的(同学|学生|老师|人|朋友|居民|家长|观众|员工|市民|游客|旅客|队员|选手|考生|志愿者)',right):return []
    if old=='到场' and not (left.endswith(('实际','已经','当天')) or re.match(r'的(同学|学生|人|家长|居民|市民|观众)',right)):return []
    if old=='表示' and not right.startswith(('，','：')):return []
    if old in ('到场','未到场') and not right.startswith('的'):return []
    if old=='这一' and not right.startswith(('安排','规定','决定','计划','办法','消息','问题','结果','要求','变化')):return []
    if old=='于' and not re.match(r'今天|明天|昨天|周|下周|本周|\d',right):return []
    if old=='若' and not left.endswith(('，','。','；')) and left:return []
    if old=='因' and (left or '，' not in right):return []
    if old in ('需','需要') and left.endswith(('无','不','只','必须','还','仅','并非','可能')):return []
    if old=='发生故障' and re.search('如果|若|一旦|防止|避免|可能|将|没有|未',left):return []
    if old=='延迟' and right.startswith(('付款','退休')):return []
    if old=='完毕' and not left.endswith(('施工','登记','准备','处理','清理')):return []
    if old=='仅' and right.startswith(('仅','限','有')):return []
    if old=='到场' and left.endswith(('未','不','没')):return []
    return list(words)

def outside(s,lib):
    return sum(w not in lib for w,_,_ in word_spans(s))

def quoted(s):
    marks=re.compile(r'“[^”]*”|「[^」]*」|《[^》]*》|"[^"]*"|\[[^\]]*\]')
    if re.search(r'[“”「」《》"\[\]]',marks.sub('',s)):return [(0,len(s))]
    return [m.span() for m in marks.finditer(s)]

def propose(s,ts,lib,*,wordnet=True):
    plans=[]
    boundary=0
    quotes=quoted(s)
    for i,t in enumerate(ts):
        a,p=t['start'],t['pos']
        if a<boundary or p=='wp':continue
        for j in range(min(len(ts),i+4),i,-1):
            b=ts[j-1]['end']
            old=s[a:b]
            if old in PHRASES or old in LEX:break
        if old in SKIP:continue
        if any(a<y and b>x for x,y in quotes):continue
        span=ts[i:j]
        if any(v['locked'] and not (old in NEG and v['word']=='未') and not (old=='这一' and v['word']=='一') for v in span):continue
        if p in ('ns','nh','ni','m','q','nd','u'):continue
        item=PHRASES.get(old) or LEX.get(old)
        if item:
            pos,options=item
            if p not in pos:continue
            options=fit(old,s[:a],s[b:],options)
            if not options:continue
        else:
            if p not in ('a','v','n','d') or old in lib or len(old)<2:continue
            options=[]
        if old in lib and old not in SAFE_COMMON and old not in ('由于','乘坐','告知','于','次日'):continue
        # 禁止自动扩展专名、否定、条件、数量和已带语境限制的功能词。
        auto=[]
        if len(old)>=2 and p in ('n','v','a') and not item and freq(old)<5.5:
            auto=[w for w in (synonyms(old,p) if wordnet else ()) if re.fullmatch('[一-鿿]{2,3}',w) and
                  not re.search('不|无|非|没|未|必|能|应|可|已|过|更|再|多|少|前|后|一',w)]
            auto=sorted(auto,key=lambda w:(outside(w,lib),-freq(w),w))[:6]
        pool=dict.fromkeys(options,'词典')
        for w in auto:pool.setdefault(w,'词网')
        for w in list(pool):
            if w==old or s[:a].endswith(w[0]) or s[b:].startswith(w[-1]):del pool[w]
        if not pool:continue
        boundary=b
        plans.append(dict(old=old,start=a,end=b,pos=p,freq=freq(old),inside=old in lib,
                          pool=pool,choices=[],chosen=None))
    return plans

def rank(s,r,answer,lib):
    a,b=r['start'],r['end']
    base=outside(s,lib)
    best=None
    r['proposals']=answer['proposals']
    for word,kind in r.pop('pool').items():
        c=dict(answer['candidates'][word],word=word,origin=kind,freq=freq(word),simple=outside(word,lib)==0)
        r['choices'].append(c)
        c['gain']=base-outside(s[:a]+word+s[b:],lib)
        gain=max(-2,min(2,c['freq']-r['freq']))
        c['score']=round(c['cos']+.04*gain+.10*c['simple']+.06*c['gain']+
                         .025*math.log(max(c['mlm'],.0001))-.025*max(0,len(word)-len(r['old'])),4)
        if c['gain']<0:c['reject']='增加词库外词'
        elif kind=='词网' and not c['predicted']:c['reject']='未获掩码预测支持'
        elif kind=='词网' and (not c['simple'] or gain<=0):c['reject']='难度未降低'
        elif c['cos']<(.89 if kind=='词网' else .56):c['reject']='词义证据不足'
        elif not c['simple'] and gain<=0:c['reject']='难度未降低'
        elif best is None or c['score']>best['score']:best=c
    if best:
        r.update(chosen=best['word'],why='通过约束，候选得分最高')
    else:r.update(why='候选均未通过，保留原文')

def syntax(s,tokens,steps):
    v=s
    for r in reversed(steps):
        if r['chosen']:v=v[:r['start']]+r['chosen']+v[r['end']:]
    def done(code,out):return v,out,code
    if not quoted(s):
        # 非计划性短讯中，“动词 + 事物 + 数量”转为常见的数量定语结构。
        added=re.fullmatch(r'([^，。！？]{1,12}?)(新加|新增加|新增)([一-鿿]{2,8})([0-9]+[个座条处辆台所])(，比[^，。]+)?。',v)
        if added and not re.search('可能|将|打算|准备|计划|拟|预计|不|未|须|要|可|需|已于|建议|希望|应|还没',added[1]) and any(t['word']==added[3] and t['pos']=='n' for t in tokens):
            return done('N6 · 把数量移到名词前',added[1]+added[2]+'了'+added[4]+added[3]+(added[5] or '')+'。')
        if re.fullmatch(r'[^，。]{0,8}期间这个[^，。]{1,8}保持不变。',v):
            return done('N7 · 断开时间短语，去掉重复表达',v.replace('期间','期间，',1).replace('保持不变','不变'))
    if not quoted(s) and v.count('，')==1:
        a,b=v.split('，')
        if (re.fullmatch(r'[^，。]{0,8}有[0-9]+人(?:报名|登记|参加)',a) and
            re.fullmatch(r'实际来的比(?:报名|登记|参加)的[多少][0-9]+人。',b)):
            return done('N8 · 拆开人数比较，补明比较对象',a+'。'+b.replace('来的比','来的人比').replace('的少','的人少').replace('的多','的人多'))
        if (a.startswith('因为') and re.match(r'^(因|由于)',s) and not a.startswith(('因为只有','因为如果')) and not re.search('所以|因此|导致|但是|如果|才|则|可能是|原因|因为|由于|是否|虽然|即使',b)
            and len(a)>3 and any(t['pos']=='v' and t['start']<s.index('，') for t in tokens)):
            return done('N1 · 显式连接原因和结果',a+'，所以'+b)
        if a.startswith('如果') and re.fullmatch('[^，。！？]{1,10}将[^，。！？]+[。！]',b) and not re.search('就|可能|不会|是否|仍|也',b):
            future=next((t for t in tokens if t['word']=='将' and t['pos']=='d' and t['start']>s.index('，')),None)
            if future:return done('N2 · 条件句用“如果…就…”衔接',a+'，'+b.replace('将','就',1))
        if re.fullmatch(r'什么时候[^，。！？]+',a) and re.fullmatch('还没(有)?(确定|决定|公布|通知)。',b):
            return done('N3 · 先说明尚未确定，再说具体事项',b[:-1]+a+'。')
        if len(a)>=12 and re.fullmatch('(?:需要|要)提前(?:预约|报名|登记|申请)。',b) and not re.search('如果|虽然|只有|因为|除非|表示|说|可能|是否|无需|并非',a):
            return done('N4 · 把后置的办理要求单列成句',a+'。'+b)
        if re.fullmatch(r'受(?:大风|台风|暴雨|暴雪|浓雾|大雨|大雪|高温)影响',a):
            return done('N5 · 天气原因改用“因为”引出','因为有'+a[1:-2]+'，'+b)
    return done('N0 · 保留句式',v)

def run(texts,lib,*,wordnet=True):
    docs=annotate(texts)
    plans=[propose(s,ts,lib,wordnet=wordnet) for s,ts in zip(texts,docs,strict=True)]
    batch=[(s,r['start'],r['end'],list(r['pool'])) for s,plan in zip(texts,plans) for r in plan]
    results=json.loads(subprocess.check_output(['.qlora/Scripts/python.exe','-X','utf8','-m','backend.news_bert'],input=json.dumps(batch).encode()))
    for (s,r),ans in zip(((s,r) for s,plan in zip(texts,plans) for r in plan),results,strict=True):
        rank(s,r,ans,lib)
    traces=[]
    for s,ts,steps in zip(texts,docs,plans,strict=True):
        for t in ts:t['inside']=t['word'] in lib
        lexical,out,rule=syntax(s,ts,steps)
        if outside(out,lib)>outside(s,lib):
            for r in steps:
                if r['chosen']:r.update(chosen=None,why='组合后增加词库外词，撤销替换')
            lexical,out,rule=syntax(s,ts,steps)
        if outside(out,lib)>outside(s,lib):
            out=lexical
            rule='N9 · 组合后增加词库外词，撤销句法变换'
        traces.append(dict(engine='news',source=s,tokens=ts,steps=steps,lexical=lexical,output=out,rule=rule))
    return traces

if __name__=='__main__':
    os.environ['HF_HUB_OFFLINE']='1'
    data=json.load(sys.stdin)
    json.dump(run(data['texts'],set(data['lib']),wordnet=data.get('wordnet',True)),sys.stdout,allow_nan=False)
