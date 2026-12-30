"""J 保留 I 的本地 BERT、句法和最终检查。两组同批排序，只改变给 4B 的参考词。"""
import json,sys,os
from .i_engine import run,request
from .nlp_h import simple,freq
from .h_news import SKIP

def reason(r,w,lib,news):
    if min(r['checks'][w])<=0:return '8B 未在两种顺序下都判为可互换'
    if news and r['extra'] and r['old'] in SKIP:return '保留新闻分支保护的事件或状态词'
    if w in r['lex']:return ''
    if r['extra'] and r['pos']=='n' and w not in r['wn']:return '新增名词缺少词网依据'
    if not simple(w,lib):return '自动候选不能完全由小学词组成'
    if freq(w)<=freq(r['old']):return '自动候选没有更常用'
    return ''

def run_both(plans,lib):
    jobs=[]
    for arm in ('plain','guided'):
        for t in plans:
            steps=[]
            for r in t['steps']:
                pool={}
                for name,words in [('词典',r['lex']),('词网',r['wn']),('本地 4B',r[arm]['words'])]:
                    for w in words:pool.setdefault(w,[]).append(name)
                rejected={w:why for w in pool if (why:=reason(r,w,lib,t['news']))}
                step={k:r[k] for k in ('old','start','end','pos','primary','phrases','key','plain','guided')}
                step.update(extra=False,supplement=r['extra'],sense=r[arm]['sense'],origins=pool,
                            checks={w:r['checks'][w] for w in pool},words=[w for w in pool if w not in rejected],blocked=rejected)
                steps.append(step)
            jobs.append(dict(t,steps=steps))
    # 只有词网支持的新闻候选必须满足 H 的掩码和相似度要求。
    lookup={}
    for t in jobs:
        if t['news']:
            for r in t['steps']:
                for w in r['words']:
                    if r['origins'][w]==['词网']:
                        lookup.setdefault((t['source'],r['start'],r['end'],w),[]).append(r)
    probes=[(s,a,b,[w]) for s,a,b,w in lookup]
    for key,res in zip(lookup,request('news_bert',probes),strict=True):
        w=key[-1]
        c=res['candidates'][w]
        if not c['predicted'] or c['cos']<.89:
            for r in lookup[key]:
                r['words'].remove(w)
                r['blocked'][w]='单一词网来源缺少掩码命中或相似度不足 0.89'
    results=run(jobs,lib)
    for t in results:
        for r in t['steps']:
            r['excluded']+=list(map(list,r.pop('blocked').items()))
            r['words']=list(r['origins'])
            if r['words'] and not r['choices']:r['why']='所有候选均被排除'
            for c in r['choices']:c['origin']=' + '.join(r['origins'][c['word']])
    return results

if __name__=='__main__':
    os.environ['HF_HUB_OFFLINE']='1'
    data=json.load(sys.stdin)
    json.dump(run_both(data['plans'],set(data['lib'])),sys.stdout,allow_nan=False)
