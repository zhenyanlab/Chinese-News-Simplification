"""独立候选来源。与 106 共用新闻、古诗文各自的 BERT 计算、排序、句法规则。"""
import json,sys,subprocess,re,os
from . import nlp_h as classic, h_news as news

def guard(s,r,w):
    old=r['old']
    a,b=r['start'],r['end']
    if r['extra']:return '补查词位仅供查看，保持与 H 相同的替换范围'
    if old=='这一' and w!='这个':return '保留指代与数量'
    if len(w)==1 and (r['pos']=='nt' or re.search('早晨|清晨|夜晚|早上|上午|傍晚|时候',r['sense'])):
        return '单字难以明确表示时间'
    if w in ('人','事','物','东西'):return '泛化可能丢失信息'
    if old.endswith('完毕') and not w.startswith(old[0]) and old[:-2] not in w:
        return '未保留具体动作'
    if s[:a].endswith(w[0]) or s[b:].startswith(w[-1]):return '与相邻文字重复'
    if w==old or old in w and len(old)>1:return '保留难词或扩写'
    if re.search(r'[零一二三四五六七八九十百千万亿两]',w) and not re.search(r'[零一二三四五六七八九十百千万亿两]',old):
        if not w.startswith(('一位','一个','一些','一直','一起','一样','一下')):return '避免引入数量'
    if old in news.NEG and not w.startswith('没'):return '否定必须保留'
    if old in ('尚未','仍未') and not (w.startswith(('还没','仍没','依然没','还未','仍未'))):return '保留尚未发生的状态'
    if old=='是否' and w not in ('要不要','是不是','能不能','会不会'):return '保留两种可能'
    if old=='仅' and w not in ('只','仅仅','只是'):return '保留范围限制'
    if old in ('因','由于') and w not in ('因为','由于','因'):return '保留因果关系'
    if old=='若' and w not in ('如果','假如','要是','假使'):return '保留条件'
    if old not in news.NEG|{'尚未','仍未','是否','停航','无法','不变','无需'} and re.search('不|从未|没有|不得|不可|不能',w):return '避免新增否定'
    if any(x in w and x not in old for x in ('必须','可能','也许','已经','永远','全部','一定','取消','停业','只能','所有','临时','暂时')):
        return '避免增减限定条件'
    if len(w)>max(4,len(old)*2+1):return '避免用长解释替代短词'
    return ''

def request(module,batch):
    if not batch:return []
    return json.loads(subprocess.check_output(['.qlora/Scripts/python.exe','-X','utf8','-m','backend.'+module],input=json.dumps(batch).encode()))

def run(items,lib):
    jobs=[];other=[]
    for t in items:
        s=t['source']
        for r in t['steps']:
            r.update(freq=classic.freq(r['old']),inside=r['old'] in lib,chosen=None,choices=[],excluded=[])
            pool={}
            for w in r['words']:
                reason=guard(s,r,w)
                if reason:r['excluded'].append([w,reason])
                else:pool[w]='本地 Qwen'
            if not pool:
                r['why']='没有可直接替换的候选' if not r['words'] else '未通过候选检查'
                continue
            if t['news']:
                r['pool']=pool
                jobs.append((s,r))
            else:
                for w in pool:
                    c=dict(word=w,origin='本地 Qwen',freq=classic.freq(w),simple=classic.simple(w,lib))
                    r['choices'].append(c)
                    other.append((s,r,c))
    for (s,r,c),cos in zip(other,request('h_bert',[(s,r['start'],r['end'],c['word']) for s,r,c in other]),strict=True):
        c['cos']=cos
    for (s,r),a in zip(jobs,request('news_bert',[(s,r['start'],r['end'],list(r['pool'])) for s,r in jobs]),strict=True):
        news.rank(s,r,a,lib)
    out=[]
    for t in items:
        s,steps,ts=t['source'],t['steps'],t['tokens']
        if not t['news']:
            for r in steps:classic.choose(r)
        syntax=news.syntax if t['news'] else classic.syntax
        lexical,result,rule=syntax(s,ts,steps)
        if t['news'] and news.outside(result,lib)>news.outside(s,lib):
            for r in steps:
                if r['chosen']:r.update(chosen=None,why='组合后增加词库外词，撤销替换')
            lexical,result,rule=syntax(s,ts,steps)
            if news.outside(result,lib)>news.outside(s,lib):
                result=lexical
                rule='N9 · 组合后增加词库外词，撤销句法变换'
        out.append(dict(source=s,tokens=ts,engine='news' if t['news'] else 'classic',steps=steps,
                        lexical=lexical,output=result,rule=rule))
    return out

if __name__=='__main__':
    os.environ['HF_HUB_OFFLINE']='1'
    data=json.load(sys.stdin)
    json.dump(run(data['items'],set(data['lib'])),sys.stdout,allow_nan=False)
