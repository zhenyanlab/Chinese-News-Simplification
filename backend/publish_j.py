"""108 版可重放的混合候选对照。生成阶段不读取评测卡。"""
import json,subprocess,argparse
from .j_data import prepare,guided,source,ROOT,signature,REVS,GUIDE,gpu
from .j_check import score,union
from .j_verify import INSTRUCTION
from .publish_h import primary,generate,verify_trace,text
from .experiments import load,publish
from .db import Store

def compute(plans,lib):
    def worker(texts,lib):
        raw=subprocess.check_output([str(ROOT/'.venv-h/Scripts/python.exe'),'-X','utf8','-m','backend.j_engine'],
                cwd=ROOT,input=json.dumps(dict(plans=plans,lib=sorted(lib))).encode(),timeout=300)
        return json.loads(raw)
    rows=generate([t['source'] for t in plans]*2,lib,worker)
    final=rows[len(plans):]
    for t,a,b in zip(plans,rows[:len(plans)],final,strict=True):
        a['code']='control'
        b.update(code='J',control=a)
        for r,p in zip(b['trace']['steps'],t['steps'],strict=True):r['checks_all']=p['checks']
    return final

def metrics(rows):
    from backend.precision import card
    from backend.report_metrics import norm
    def segment(lo,hi):
        hit=total=0
        subset=rows[lo-1:hi]
        for i,r in enumerate(subset,lo):
            src=norm(r['trace']['source'])
            dst=norm(r['trace']['output'])
            for old,options in card(i)[1].items():
                total+=1
                hit+=any(w in dst and w not in src for w in options) and (len(old)==1 or old not in dst)
        return dict(coverage=round(sum(r['metrics']['coverage'] for r in subset)/len(subset),2),
                    outside=sum(r['metrics']['total']-r['metrics']['inside'] for r in subset),hit=hit,total=total)
    return dict(all=segment(1,len(rows)),news=segment(17,30))

def summary(groups,lib):
    from .nlp_h import simple
    rows=[g['rows'][-1] for g in groups]
    steps=[s for r in rows for s in r['trace']['steps']]
    hinted=[r for r in steps if r['primary'] or r['phrases']]
    def stats(arm):
        pairs=[(r,w) for r in hinted for w in r[arm]['words']]
        return dict(words=len(pairs),simple=sum(simple(w,lib) for r,w in pairs),
                    exact=sum(w in lib for r,w in pairs),
                    verified=sum(simple(w,lib) and min(r['checks_all'][w])>0 for r,w in pairs),
                    positions=sum(any(simple(w,lib) and min(r['checks_all'][w])>0 for w in r[arm]['words']) for r in hinted))
    return dict(hinted=len(hinted),positions=len(steps),plain=stats('plain'),guided=stats('guided'),
                changed=sum(text(r)!=text(r['control']) for r in rows),
                swaps=sum(bool(s['chosen']) for s in steps),
                scores={k:metrics(rr) for k,rr in [('H',[g['rows'][-3] for g in groups]),
                        ('I',[g['rows'][-2] for g in groups]),('control',[r['control'] for r in rows]),('J',rows)]})

def verify_j(q,version,cfg,groups):
    meta=cfg['models']['nlp_j']
    q.execute('SELECT run_sha FROM experiment_version WHERE version=107 FOR UPDATE')
    if q.fetchone()!=(meta['base_digest'],):raise ValueError('107 对照已变化')
    q.execute('SELECT run_sha FROM experiment_version WHERE version=%s FOR UPDATE',(version,))
    old=q.fetchone()
    if old and 'nlp_j' not in load(q,old[0])[0]['models']:raise ValueError('目标属于其他实验')
    base,prior=load(q,meta['base_digest'])
    if base!=dict(cfg,models={k:v for k,v in cfg['models'].items() if k!='nlp_j'}) or prior!=[dict(g,rows=g['rows'][:-1]) for g in groups]:
        raise ValueError('J 不能修改旧版本')
    for plan,g in zip(prepare(prior),groups,strict=True):
        row=g['rows'][-1]
        for arm,b in [('plain',row['control']),('guided',row)]:
            t=b['trace']
            verify_trace(plan['source'],t)
            if text(b)!=t['output'] or plan['tokens']!=t['tokens']:raise ValueError('J 对照错位')
            for x,r in zip(plan['steps'],t['steps'],strict=True):
                if x['key']!=r['key'] or x['plain']!=r['plain']:raise ValueError('J 输入发生变化')
                pool=union(dict(x,guided=r['guided']),arm)
                if pool!=r['origins'] or set(pool)!=set(r['checks']):raise ValueError('候选来源不一致')
                if r['chosen'] and min(r['checks'][r['chosen']])<=0:raise ValueError('双向判别未通过')
                if any(v!=2 for v in map(len,r['checks'].values())):raise ValueError('缺少判别证据')

def build(db,version=108,replace=None,worker=gpu,preview=False):
    if not 108<=version<=999999:raise ValueError('请使用独立版本')
    vs,cfg,groups,pairs=source(db)
    lib=primary(db)
    plans=score(db,guided(db,prepare(groups),lib,worker),worker)
    rows=compute(plans,lib)
    for row,g in zip(rows,groups,strict=True):g['rows'].append(row)
    stats=summary(groups,lib)
    print(json.dumps(stats,ensure_ascii=False),flush=True)
    if preview:return groups
    files=['j_data.py','j_engine.py','j_check.py','j_verify.py','publish_j.py','i_qwen.py','i_engine.py','h_news.py','nlp_h.py']
    cfg['models']['nlp_j']=dict(base_digest=vs[107],rows_sha=signature(rows),stats=stats,lib_sha=signature(sorted(lib)),
        generator=list(REVS['4b']),verifier=list(REVS['8b']),guide_sha=signature(GUIDE),judge_sha=signature(INSTRUCTION),
        code={n:signature((ROOT/'backend'/n).read_text('utf8')) for n in files})
    digest,n=publish(db,version,cfg,pairs,groups,expected=replace)
    with db.connect() as c,c.cursor() as q:
        if load(q,digest)!=(cfg,groups):raise ValueError('J 快照回读失败')
    print('J',version,digest,'generation',n)
    return groups

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--version',type=int,default=108)
    p.add_argument('--replace-generation',type=int)
    p.add_argument('--preview',action='store_true')
    opt=p.parse_args()
    build(Store(),opt.version,opt.replace_generation,preview=opt.preview)
