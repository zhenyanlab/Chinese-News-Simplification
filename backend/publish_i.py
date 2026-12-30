"""I 组候选替换。只使用 A 原文和 H 的分析记录，不向教师提供对照答案。"""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
from .db import Store
from .experiments import catalog,load,publish
from .reports import signature
from .publish_h import ROOT,generate,primary,news_predict,verify_trace,text
from .core import prepare,sentences
from .i_cache import targets,pack,MODEL,PROMPT_SHA,REV

def source(db):
    with db.connect() as c,c.cursor() as q:
        vs={v['version']:v for v in catalog(q)}
        digest=vs[106]['digest']
        cfg,groups=load(q,digest)
        if cfg['models']['nlp_h']['engine']!='news' or 'nlp_i' in cfg['models']:raise ValueError('缺少 106 对照')
        q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(digest,))
        pairs=[json.loads(x[0]) for x in q.fetchall()]
        return vs,cfg,groups,pairs

def request(traces,cache,plans):
    return [dict(source=t['source'],tokens=t['tokens'],news=t.get('engine')=='news',
                 steps=[dict(**{a:b for a,b in r.items() if a!='info'},**cache[r['key']]) for r in steps])
            for t,steps in zip(traces,plans,strict=True)]

def compute(traces,lib,cache,plans):
    items=request(traces,cache,plans)
    def worker(texts,lib):
        raw=subprocess.check_output([str(ROOT/'.venv-h/Scripts/python.exe'),'-X','utf8','-m','backend.i_engine'],
                cwd=ROOT,input=json.dumps(dict(items=items,lib=sorted(lib))).encode(),timeout=300)
        return json.loads(raw)
    rows=generate([t['source'] for t in traces],lib,worker)
    for row in rows:row['code']='I'
    return rows

def metadata(base,rows):
    files=['i_cache.py','i_qwen.py','i_engine.py','publish_i.py','qlora.py','h_news.py','nlp_h.py','news_bert.py','h_bert.py']
    hashes={n:hashlib.sha256((ROOT/'backend'/n).read_bytes()).hexdigest() for n in files}
    steps=[s for row in rows for s in row['trace']['steps']]
    return dict(model=MODEL,revision=REV,mode='local NF4',code=hashes,base_digest=base,
                rows_sha=signature(rows),prompt_sha=PROMPT_SHA,cache_count=len(set(s['key'] for s in steps)),
                extra_count=sum(s['extra'] for s in steps),candidate_count=sum(len(s['words']) for s in steps))

def verify_i(q,version,cfg,groups):
    meta=cfg['models']['nlp_i']
    q.execute('SELECT run_sha FROM experiment_version WHERE version=106 FOR UPDATE')
    if q.fetchone()!=(meta['base_digest'],):raise ValueError('106 对照已变化')
    q.execute('SELECT run_sha FROM experiment_version WHERE version=%s FOR UPDATE',(version,))
    old=q.fetchone()
    if old and 'nlp_i' not in load(q,old[0])[0]['models']:raise ValueError('目标属于其他实验')
    base,prior=load(q,meta['base_digest'])
    if base!=dict(cfg,models={k:v for k,v in cfg['models'].items() if k!='nlp_i'}) or prior!=[dict(g,rows=g['rows'][:-1]) for g in groups]:
        raise ValueError('I 不能修改已有组')
    rows=[g['rows'][-1] for g in groups]
    if metadata(meta['base_digest'],rows)!=meta:raise ValueError('I 模型或配置不符')
    for g,row in zip(prior,rows,strict=True):
        h,t=g['rows'][-1]['trace'],row['trace']
        if t['tokens']!=h['tokens'] or (t['engine']=='news')!=(h.get('engine')=='news'):raise ValueError('分析与 H 不符')
        for x,r in zip(targets(h),t['steps'],strict=True):
            info=x.pop('info')
            if any(r[k]!=v for k,v in x.items()):raise ValueError('候选词位不符')
            q.execute('SELECT item,result,prompt_sha,checksum FROM i_qwen_candidate WHERE cache_key=%s',(x['key'],))
            record=q.fetchone()
            result=dict(words=r['words'],sense=r['sense'])
            if not record or json.loads(record[0])!=info or json.loads(record[1])!=result or record[2]!=PROMPT_SHA or record[3]!=signature([x['key'],result]):
                raise ValueError('I 候选与本地模型缓存不符')
            if sorted(c['word'] for c in r['choices'])!=sorted(set(r['words'])-{w for w,_ in r['excluded']}) or (r['chosen'] and (r['chosen'] not in r['words'] or r['extra'])):
                raise ValueError('I 替换来源不符')

def build(db,version=107,replace=None,offline=False,warm=False,ask=None):
    if not 107<=version<=999999:raise ValueError('I 组需独立版本')
    vs,cfg,groups,pairs=source(db)
    if version in vs:
        with db.connect() as c,c.cursor() as q:
            if 'nlp_i' not in load(q,vs[version]['digest'])[0]['models']:raise ValueError('目标属于其他实验')
    traces=[g['rows'][-1]['trace'] for g in groups]
    plans=[targets(t) for t in traces]
    cache=pack(db,plans,offline,ask)
    if warm:return
    rows=compute(traces,primary(db),cache,plans)
    for g,row in zip(groups,rows,strict=True):g['rows'].append(row)
    cfg['models']['nlp_i']=metadata(vs[106]['digest'],rows)
    digest,n=publish(db,version,cfg,pairs,groups,expected=replace)
    with db.connect() as c,c.cursor() as q:
        if load(q,digest)!=(cfg,groups):raise ValueError('I 快照回读失败')
    print(version,digest,'generation',n,'rows',len(rows),'swaps',sum(bool(s['chosen']) for r in rows for s in r['trace']['steps']))
    return groups

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--offline',action='store_true')
    p.add_argument('--warm-only',action='store_true')
    p.add_argument('--stdin',action='store_true')
    p.add_argument('--details',action='store_true')
    p.add_argument('--version',type=int,default=107)
    p.add_argument('--replace-generation',type=int)
    args=p.parse_args()
    db=Store()
    if not args.stdin:
        return build(db,args.version,args.replace_generation,args.offline,args.warm_only)
    texts=sentences(prepare(sys.stdin.read().strip()))
    lib=primary(db)
    traces=news_predict(texts,lib)
    plans=[targets(t) for t in traces]
    cache=pack(db,plans,args.offline)
    if not args.warm_only:
        for row in compute(traces,lib,cache,plans):
            print(json.dumps(row,ensure_ascii=False) if args.details else text(row))

if __name__=='__main__':main()
