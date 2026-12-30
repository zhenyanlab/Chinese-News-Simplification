from .j_data import memo,gpu,ROOT,signature,REVS
from .j_verify import INSTRUCTION
import math

def union(r,arm):
    pool={}
    for name,words in [('词典',r['lex']),('词网',r['wn']),('本地 4B',r[arm]['words'])]:
        for word in words:
            if name not in pool.setdefault(word,[]):pool[word].append(name)
    return pool

def score(db,plans,worker=gpu):
    items=[]
    for t in plans:
        for r in t['steps']:
            for word in union(r,'plain')|union(r,'guided'):
                items.append([t['source'],r['start'],r['end'],word])
    def infer():
        scores=worker('j_verify',items)
        if len(scores)!=len(items) or any(len(p)!=2 or not all(math.isfinite(x) for x in p) for p in scores):
            raise ValueError('双向验证不完整')
        return scores
    result=memo(db,'bidirectional',[REVS['8b'],INSTRUCTION,signature((ROOT/'backend/j_verify.py').read_text('utf8')),items],infer)
    by_key={tuple(k):v for k,v in zip(items,result,strict=True)}
    for t in plans:
        for r in t['steps']:
            r['checks']={w:by_key[t['source'],r['start'],r['end'],w] for w in union(r,'plain')|union(r,'guided')}
    return plans
