"""只发布通过完整性和同题校验的 110 快照。"""
from .compare_score import CODES,assemble,score,Store,text,signature,primary,measure,analyse
from .experiments import load,store_snapshot
from .publish_h import verify_trace
from .process_format import parse,INSTRUCTION
from .fetch_qlora import REVS

def average(values):
    # 单句指标是一位小数。用整数累加，按四舍五入显示两位。
    n=len(values)
    return (sum(round(x*10) for x in values)*10+n//2)//n/100 if n else None

def summary(groups):
    results={}
    for j,code in enumerate(CODES[1:],1):
        rows=[g['rows'][j] for g in groups]
        passed=[r for r in rows if not r['review']['failed']]
        results[code]=dict(failed=len(rows)-len(passed),unchanged=sum(not r['metrics']['difference'] for r in rows),
            changed_ok=sum(bool(r['metrics']['difference']) for r in passed),
            coverage=average([r['metrics']['coverage'] for r in rows]),
            hits=sum(len(r['matched']) for r in passed),targets=sum(len(g['ref']) for g in groups),
            mean=average([r['review']['total'] for r in passed]))
    return results

def validate(groups,base,lib):
    if len(groups)!=100:raise ValueError('评测集不完整')
    for idx,(g,b) in enumerate(zip(groups,base,strict=True),1):
        if g['id']!=idx or {k:v for k,v in g.items() if k!='rows'}!={k:v for k,v in b.items() if k!='rows'}:raise ValueError('原文标识错位')
        if ''.join(r['code'] for r in g['rows'])!=CODES:raise ValueError('缺行或错位')
        if [{k:v for k,v in r.items() if k not in ('review','initial','audit')} for r in g['rows'] if r['code'] in 'ADK']!=b['rows']:raise ValueError('109 对照不一致')
        src=text(b['rows'][0])
        terms=measure(src,lib)['total']
        seen={}
        for r in g['rows'][1:]:
            code=r['code']
            dst=text(r)
            if not dst.strip() or not r.get('review'):raise ValueError('缺少正文或评分')
            if code in 'BCEFG' and (r['raw'] if code=='B' else parse(r['raw'])[0])!=dst:raise ValueError('正文不符')
            if code in 'HIJ':
                verify_trace(src,r['trace'])
                if dst!=r['trace']['output']:raise ValueError('轨迹错位')
            if analyse(code,dst,src,lib)!=(r['parts'],r['metrics']):raise ValueError('词表统计不符')
            check=dict(r)
            score(check,src,terms,g['ref'],r['review'])
            if check!=r or seen.setdefault(dst,r['review'])!=r['review']:raise ValueError('同题评分不一致')

def publish(db,vs,cfg,groups,sig):
    lib=primary(db)
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT version,run_sha FROM experiment_version WHERE version IN (108,109) ORDER BY version FOR UPDATE')
        if dict(q.fetchall())!={i:vs[i] for i in (108,109)}:raise ValueError('来源已更改')
        base_cfg,base=load(q,vs[109])
        if load(q,vs[108])[0]!=cfg or signature(sorted(lib))!=base_cfg['demand_report']['lib_sha']:raise ValueError('版本或词表不符')
        validate(groups,base,lib)
        from .compare_audit import history,review
        known=history(cfg,load(q,vs[108])[1])
        for g in groups:
            for r in g['rows'][1:]:
                expected,label=review(known,text(g['rows'][0]),text(r),r.get('initial',r['review']))
                if r.get('audit','')!=label or any(r['review'][k]!=v for k,v in expected.items()):
                    raise ValueError('语义复核记录不一致')
        meta=dict(layout='all100',source108=vs[108],source109=vs[109],prompts=sig,instruction=INSTRUCTION,
            teacher='deepseek-flash',judge='deepseek-flash',wordnet=False,weights={k:cfg['models'][k] for k in ('sft','dpo','grpo')},
            base_models={k:list(REVS[k]) for k in ('4b','8b')},lexicon=signature(sorted(lib)),stats=summary(groups))
        config=dict(comparison=meta,models={})
        key=signature([config,groups])
        generation=store_snapshot(q,110,key,config,[],groups,None)
        c.commit()
    print('published',key,generation,meta['stats'])
    return key

if __name__=='__main__':
    db=Store()
    publish(db,*assemble(db))
