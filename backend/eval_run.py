"""按需查词评测。推理只收到题材和原文，独立缓存不影响用户的实时查词记录。"""
import json
from .db import Store
from .experiments import load,catalog
from .eval_cases import cases
from .report_metrics import norm
from .demand import Query,Worker,EDITION,lexicon,targets,compute
from .j_data import memo
from .lessons import TRAIN,VALID

def source(db):
    with db.connect() as c,c.cursor() as q:
        vs={v['version']:v['digest'] for v in catalog(q)}
        data=cases(load(q,vs[108])[1])
        q.execute("SELECT DISTINCT p.article FROM reading_release_v2 a JOIN reading_pool_v2 p ON a.doc_id=p.doc_id")
        blocked={norm(x) for (a,) in q.fetchall() for x in a.splitlines()}
        q.execute("SELECT DISTINCT run_sha FROM experiment_item WHERE kind='sample'")
        for key, in q.fetchall():
            q.execute("SELECT payload FROM experiment_item WHERE kind='sample' AND run_sha=%s",(key,))
            for raw, in q.fetchall():
                sample=json.loads(raw)
                blocked.add(norm(sample.get('original','')))
                blocked.update(norm(x) for x in sample.get('lines',[]))
        blocked.update(norm(x.split('|')[0]) for x in (TRAIN+'\n'+VALID).splitlines())
        overlap=[x['id'] for x in data[36:] if norm(x['source']) in blocked]
        if overlap:raise ValueError(f'与已有语料重复 {overlap}')
        return vs[108],data,lexicon(q)

def predict(db,cases_in,lib):
    nlp=Worker('.venv-h')
    gpu=Worker('.qlora')
    def run(s,kind):
        domain='新闻' if kind=='新闻' else '古诗文'
        x=Query(text=s,domain=domain)
        ts=nlp.ask(dict(op='nlp',text=s))
        plan=targets(x,ts,lib)
        result=compute(x,plan,lib,gpu.ask,lambda _:None)
        return dict(result,tokens=ts)
    try:
        output=[]
        for i,(s,kind) in enumerate(cases_in,1):
            result=memo(db,'eval-demand',[EDITION,s,kind],lambda:run(s,kind))
            output.append(result)
            if i%10==0:print('evaluated',i,'calls',sum(x['calls'] for x in output),flush=True)
        return output
    finally:
        nlp.close()
        gpu.close()

def execute(db):
    digest,items,lib=source(db)
    runs=predict(db,[(x['source'],x['kind']) for x in items],lib)
    return digest,items,lib,runs

if __name__=='__main__':execute(Store())
