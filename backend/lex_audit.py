"""两次 GRPO 在相同测试样本上配对检查替换，不向对齐模型发送版本号。"""
import json,sys
from .experiments import load,signature
from .replace_reward import align,replacements
from .report_metrics import norm
from .grpo_reward import Store,client,SYSTEM,sha

def text(r):
    return ''.join(w for w,_ in r['parts'])

def checked_pairs(x,y,valid,lib):
    # 独立复核允许补上初评漏标。保留原始提议，所有复核结果都重新过相同的词表、边界和去重检查。
    if not isinstance(valid,list) or any(not isinstance(p,list) or len(p)!=2 or
        any(not isinstance(t,str) or not t for t in p) for p in valid):
        raise ValueError('无效的替换对')
    mapping=dict(ok=True,swaps=[{'from':a,'to':b} for a,b in valid])
    if replacements(x,y,mapping,lib)!=valid:raise ValueError('无效的替换对')

def compare(db,groups,cfg,vs,lib,ask=None,confirm=None):
    second=cfg['models']['grpo']
    focus=second.get('focus')
    baseline=focus['baseline'] if focus else 101
    audit_digest=vs[baseline]['digest']
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS lexical_audit (
          run_sha CHAR(64) PRIMARY KEY, proposals JSON NOT NULL, approved JSON)""")
        previous,old=load(q,audit_digest)
        if focus:
            q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(audit_digest,))
            data=json.loads(json.dumps([json.loads(p) for p, in q.fetchall()],sort_keys=True))
            if len(data)!=120 or sha(data)!=previous['data_sha'] or sha(data[:20])!=focus['valid_sha']:
                raise ValueError('验证集或旧数据不一致')
        c.commit()
    first=previous['models']['grpo']
    extra=('alignment_sha','reward_sha','replacement_bonus') if focus else ('data_sha',)
    if 'calibration' in second:
        extra=('data_sha','alignment_sha','replacement_bonus','epochs','revision')
        if (baseline!=103 or first['reward_sha']!=sha(SYSTEM['grpo'])
            or second['reward_sha']!=sha(SYSTEM['grpo_semantic'])
            or first['focus']['corpus_sha']!=focus['corpus_sha']):
            raise ValueError('校准对照条件错误')
    for field in ('parent_sha','prompt_sha','lr','seed','group','batch','train','valid','updates','beta','clip',*extra):
        if first[field]!=second[field]:raise ValueError('条件不一致 '+field)
    items=[]
    for prev,g in zip(old,groups,strict=True):
        if prev['rows'][:-1]!=g['rows'][:-1]:raise ValueError('对照组变化')
        a=text(g['rows'][0])
        x=dict(original=a,chosen=a)
        for row in (prev['rows'][-1],g['rows'][-1]):
            items.append((x,text(row)))
    key=signature([items,sha(SYSTEM['lex_align']),audit_digest,second['test_sha']])
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT proposals,approved FROM lexical_audit WHERE run_sha=%s',(key,))
        row=q.fetchone()
    if row:
        proposals=json.loads(row[0])
    else:
        if not ask:raise ValueError('未评估')
        proposals=align(items,ask,lib)
        with db.connect() as c,c.cursor() as q:
            q.execute('INSERT INTO lexical_audit VALUES(%s,%s,NULL)',(key,json.dumps(proposals,ensure_ascii=False)))
            c.commit()
    approved=json.loads(row[1]) if row and row[1] else None
    candidates=[replacements(x,y,p,lib) for (x,y),p in zip(items,proposals,strict=True)]
    selection=confirm if confirm is not None else approved
    if selection is not None:
        if approved is not None and selection!=approved:raise ValueError('已有审核记录')
        if len(selection)!=len(items):raise ValueError('审核不完整')
        seen={}
        if focus and selection[::2]!=[g['rows'][-1]['replacements'] for g in old]:
            raise ValueError('对照版替换标注不一致')
        for (x,y),valid in zip(items,selection,strict=True):
            checked_pairs(x,y,valid,lib)
            if seen.setdefault((x['original'],y),valid)!=valid:raise ValueError('同文替换不一致')
    if confirm is not None:
        with db.connect() as c,c.cursor() as q:
            q.execute('UPDATE lexical_audit SET approved=%s WHERE run_sha=%s AND approved IS NULL',(json.dumps(confirm,ensure_ascii=False),key))
            q.execute('SELECT approved FROM lexical_audit WHERE run_sha=%s',(key,))
            approved=json.loads(q.fetchone()[0])
            if approved!=confirm:raise ValueError('已有审核记录')
            c.commit()
    return key,old,items,candidates,approved

def attach_pairs(db,groups,cfg,vs,lib):
    key,old,items,candidates,confirmed=compare(db,groups,cfg,vs,lib)
    if not confirmed:raise ValueError('缺少替换复核')
    summary=[]
    for offset,rows in enumerate((old,groups)):
        counts=[]
        for i,g in enumerate(rows):
            r=g['rows'][-1]
            accepted=[] if r['review']['failed'] else confirmed[2*i+offset]
            if offset:r['replacements']=accepted
            counts.append(len(accepted))
        summary.append(dict(swaps=sum(counts),changed=sum(n>0 for n in counts),
                    failed=sum(g['rows'][-1]['review']['failed'] for g in rows),
                    copies=sum(norm(text(g['rows'][0]))==norm(text(g['rows'][-1])) for g in rows)))
    baseline=cfg['models']['grpo'].get('focus',{}).get('baseline',101)
    cfg['replacement_audit']=dict(key=key,baseline=vs[baseline]['digest'],results=summary)

if __name__=='__main__':
    from .publish_grpo import prepare
    db=Store()
    vs,cfg,_,groups,lib,_=prepare(db,104 if '--semantic' in sys.argv else 103 if '--focus' in sys.argv else 102)
    _,_,items,candidates,_=compare(db,groups,cfg,vs,lib,client(sys.stdin.readline().strip()))
    for i,((x,y),pairs) in enumerate(zip(items,candidates)):
        if pairs:print(i,i//2+1,'old' if i%2==0 else 'new',x['original'],y,pairs)
