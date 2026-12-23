"""审核 G 的 36 句输出。保存前核对训练轨迹、权重、数据、评审来源及原五行。"""
import json,sys,hashlib
from .grpo_reward import source,primary,sha,SYSTEM,Store,client
from .report_metrics import analyse,measure,norm
from .experiments import publish,signature
from .grpo_run import stored_meta,training_job,BONUS,grpo_source
from .quality import assess,adjudicate,grade,jobs
from .publish_control import archive
from .process_format import parse,ROOT
from tests.process_inputs import CASES

def verify_samples(pairs,records):
    expected=set(range(20,120))
    for stage in ('before','after'):
        r=records[stage,-1]
        if [v['i'] for v in r['rows']]!=list(range(20)) or len(r['scores'])!=20:raise ValueError('验证不完整')
    for step in range(13):
        batch=records['train',step]
        if len(batch['rows'])!=(16 if step==12 else 32) or len(batch['scores'])!=len(batch['rows']):
            raise ValueError('采样数量错误')
        for k in range(0,len(batch['rows']),4):
            indexes={r['i'] for r in batch['rows'][k:k+4]}
            if len(indexes)!=1 or not indexes<=expected:raise ValueError('重复或泄漏')
            expected-=indexes
    if expected:raise ValueError('训练不完整')
    for x in pairs:
        if any(norm(s) in {norm(a[i]) for a,i in CASES} for s in x['lines']):raise ValueError('评测重叠')

def prepare(db,version=101):
    vs,cfg,groups,pairs=grpo_source(db,version)
    parent=cfg['models']['sft']
    job,run=training_job(cfg,pairs,version)
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT stage,batch_id,payload FROM grpo_record WHERE run_id=%s',(run,))
        records={(stage,b):json.loads(data) for stage,b,data in q.fetchall()}
    verify_samples(pairs,records)
    result=records['test',0]
    meta=result['meta']
    if result['signature']!=job['signature'] or len(result['raw'])!=36:raise ValueError('测试集不匹配')
    if meta['parent_sha']!=parent['adapter_sha'] or meta['data_sha']!=sha(pairs):raise ValueError('训练来源错误')
    if meta['prompt_sha']!=parent['prompt_sha'] or len(meta['history'])!=13:raise ValueError('模型记录错误')
    if sum(h['active'] for h in meta['history'])==0:raise ValueError('无有效奖励差异')
    path=ROOT/'weights'/{101:'grpo-101-pilot',102:'grpo-102-align',103:'grpo-103-focus',104:'grpo-104-semantic'}[version]
    if stored_meta(json.loads((path/'complete.txt').read_text()))!=meta:raise ValueError('权重记录错误')
    if hashlib.sha256((path/'adapter_model.safetensors').read_bytes()).hexdigest()!=meta['adapter_sha']:
        raise ValueError('权重校验失败')
    cfg['models']['grpo']=dict(meta,path='weights/published/'+meta['adapter_sha'],run=run,
        reward_sha=sha(SYSTEM['grpo_semantic' if version==104 else 'grpo']),test_sha=signature(result),base_experiment=vs[100]['digest'])
    if version in (102,103,104):
        if 'lex_check' not in {k[0] for k in records}:raise ValueError('缺少替换预检')
        cfg['models']['grpo'].update(replacement_bonus=BONUS,alignment_sha=sha(SYSTEM['lex_align']))
    if version==104:
        from .calibration import benchmark,held_cases
        calibration=benchmark(db)
        if records.get(('calibration',0))!=calibration:raise ValueError('语义校准记录不一致')
        cfg['models']['grpo']['calibration']=dict(calibration,cases=held_cases(db,calibration))
    if version in (103,104):
        cfg['models']['grpo']['focus']=dict(baseline=version-1,corpus_sha=sha(pairs[20:]),valid_sha=sha(pairs[:20]),
            unique=len({s for r in pairs[20:] for s,t in r['targets']}),
            classic=sum(r['category']=='仿古' for r in pairs[20:]))
    lib=primary(db)
    for (a,i),g,raw in zip(CASES,groups,result['raw'],strict=True):
        if a[i]!=''.join(w for w,_ in g['rows'][0]['parts']):raise ValueError('原文错位')
        text,_,fmt=parse(raw)
        if fmt!='仅改写':raise ValueError('G 行格式不符')
        parts,m=analyse('G',text,a[i],lib)
        g['rows'].append(dict(code='G',parts=parts,metrics=m,raw=raw))
    items=[(k,v) for k,v in jobs(groups) if k.endswith('G')]
    return vs,cfg,pairs,groups,lib,items

def finish(db,vs,cfg,pairs,groups,lib,items,reviews,version=101):
    final=adjudicate(db,items,reviews)
    for g,(_,x) in zip(groups,items,strict=True):
        new=g['rows'][-1]
        n=measure(x['原句'],lib)['total']
        new['review']=grade(final[str(g['id'])+'G'],new['metrics'],n)
        for other in g['rows'][1:-1]:
            if new['parts']==other['parts']:
                if new['review']!=other['review']:raise ValueError(f"相同答案复核不一致 {g['id']}")
    meta=cfg['models']['grpo']
    path=ROOT/'weights'/{101:'grpo-101-pilot',102:'grpo-102-align',103:'grpo-103-focus',104:'grpo-104-semantic'}[version]
    if archive(path,meta['adapter_sha'])!=meta['path']:raise ValueError('权重路径错误')
    if version in (102,103,104):
        from .lex_audit import attach_pairs
        attach_pairs(db,groups,cfg,vs,lib)
        if version==104:
            from .precision import rubric
            cfg['rubric']=rubric(groups,lib)
        return publish(db,version,cfg,pairs,groups)
    if vs[101]['generation']==1 and vs[101]['digest']!=vs[100]['digest']:raise ValueError('101 不再是原副本')
    return publish(db,101,cfg,pairs,groups,expected=1)

if __name__=='__main__':
    db=Store()
    version=104 if '--semantic' in sys.argv else 103 if '--focus' in sys.argv else 102 if '--align' in sys.argv else 101
    args=prepare(db,version)
    items=args[-1]
    reviews=assess(db,items,client(sys.stdin.readline().strip()) if '--judge' in sys.argv else None)
    if '--publish' in sys.argv:
        print(finish(db,*args,reviews,version=version))
    else:
        for (k,x),g in zip(items,args[3]):
            same=[r['code'] for r in g['rows'][1:-1] if r['parts']==g['rows'][-1]['parts']]
            print(k,''.join(same),x['原句'],x['改写'],reviews[k]['faith'],reviews[k]['why'])
