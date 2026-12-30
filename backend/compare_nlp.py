"""H/I/J 使用相同的原句和分词，不读中文词网。"""
import json,subprocess,sys
from .compare_run import inputs,memo,Store,primary,ROOT,signature
from . import publish_h as h,publish_i as i,publish_j as j,i_cache,j_data,j_check

def baseline(items,lib):
    rows=[None]*len(items)
    for news in (True,False):
        idx=[k for k,x in enumerate(items) if (x['kind']=='新闻')==news]
        def worker(texts,lib):
            if not news:return h.predict(texts,lib)
            raw=subprocess.check_output([str(ROOT/'.venv-h/Scripts/python.exe'),'-X','utf8','-m','backend.h_news'],
                input=json.dumps(dict(texts=texts,lib=sorted(lib),wordnet=False)).encode(),cwd=ROOT,timeout=360)
            return json.loads(raw)
        results=h.generate([items[k]['source'] for k in idx],lib,worker)
        for k,v in zip(idx,results,strict=True):rows[k]=v
    return rows

def nlp(db,upto='J'):
    vs,_,items,_,_=inputs(db)
    lib=primary(db)
    key=[vs[109],'no-cow-v1',signature(sorted(lib))]
    hs=memo(db,'full-h',key,lambda:baseline(items,lib))
    print('H',len(hs),flush=True)
    if upto=='H':return
    def plain():
        ts=[r['trace'] for r in hs]
        plans=[i_cache.targets(t) for t in ts]
        cache=i_cache.pack(db,plans)
        return i.compute(ts,lib,cache,plans)
    ir=memo(db,'full-i',key,plain)
    print('I',len(ir),flush=True)
    if upto=='I':return
    def guided():
        plans=j_data.prepare([dict(rows=[a,b]) for a,b in zip(hs,ir,strict=True)],wordnet=False)
        j_data.guided(db,plans,lib)
        j_check.score(db,plans)
        return j.compute(plans,lib)
    js=memo(db,'full-j',key,guided)
    print('J',len(js),flush=True)
    for src,rows in zip(items,zip(hs,ir,js,strict=True),strict=True):
        for r in rows:
            h.verify_trace(src['source'],r['trace'])
            for step in r['trace']['steps']:
                if step.get('wn') or any('词网' in c.get('origin','') for c in step['choices']):
                    raise ValueError('出现词网候选')
    return hs,ir,js
if __name__=='__main__':nlp(Store(),*sys.argv[1:])
