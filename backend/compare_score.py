"""同文同分。语义评审只收到去标识的文本与邻句。"""
import sys
from .compare_run import inputs,primary,local,text,Store,signature
from .compare_nlp import nlp
from .compare_teacher import teacher,client
from .compare_audit import history,review
from .experiments import load
from .quality import assess,jobs,grade
from .process_format import parse
from .report_metrics import analyse,measure,norm
CODES='ABCDEFGHIJK'

def matches(src,dst,targets):
    a,b=norm(src),norm(dst)
    out=[]
    for old,opts in targets.items():
        if len(old)>1 and old in b:continue
        hit=next((w for w in opts if norm(w) in b and norm(w) not in a),None)
        if hit:out.append([old,hit])
    return out

def score(row,src,src_terms,ref,verdict):
    r=grade(verdict,row['metrics'],src_terms)
    found=matches(src,text(row),ref)
    if 'matched' in row and sorted(row['matched'])!=sorted(found):raise ValueError('命中口径不一致')
    row.setdefault('matched',found)
    r['baseline_vocab']=r['vocab']
    r['vocab']=round((r['vocab']+100*(0 if r['failed'] else len(found))/len(ref))/2,1)
    r['total']=None if r['failed'] else round((45*r['faith']+20*r['natural']+10*r['brief'])/4+.25*r['vocab'],1)
    row['review']=r

def assemble(db,ask=None,partial=False):
    vs,cfg,items,groups,contexts=inputs(db)
    lib=primary(db)
    b=teacher(db)
    outputs=local(db)
    if not partial:hybrids=nlp(db)
    for j,(g,x) in enumerate(zip(groups,items,strict=True)):
        src=x['source']
        rows={r['code']:r for r in g['rows']}
        rows['B']=dict(code='B',raw=b[j]['b'],issues=b[j]['issues'])
        if b[j]['issues']:rows['B']['note']='教师自检仍有提示。'+'。'.join(b[j]['issues'])
        for code,out in outputs.items():
            raw=out['raw'][j]
            rows[code]=dict(code=code,raw=raw)
            if parse(raw)[2]!='仅改写':rows[code]['note']='模型输出格式异常，保留实际内容。'
        if not partial:
            for seq in hybrids:
                row=seq[j]
                rows[row['code']]=row
        for code,r in rows.items():
            dst=text(r) if 'parts' in r else parse(r['raw'])[0] if code!='B' else r['raw']
            parts,metrics=analyse(code,dst,src,lib)
            if r.get('metrics',metrics)!=metrics:raise ValueError('原始统计不一致')
            r.update(parts=parts,metrics=metrics)
        g['rows']=[rows[c] for c in CODES if c in rows]
    tasks=jobs(groups)
    def missing(*args):raise LookupError('评审缓存不完整')
    verdicts=assess(db,tasks,ask or missing)
    with db.connect() as c,c.cursor() as q:
        known=history(cfg,load(q,vs[108])[1])
    for x,g in zip(items,groups,strict=True):
        terms=measure(x['source'],lib)['total']
        for r in g['rows'][1:]:
            raw=verdicts[str(g['id'])+r['code']]
            verdict,label=review(known,x['source'],text(r),raw)
            if label:r.update(initial=raw,audit=label)
            score(r,x['source'],terms,g['ref'],verdict)
    return vs,cfg,groups,outputs['C']['sig']

if __name__=='__main__':
    result=assemble(Store(),client(sys.stdin.readline().strip()),'--partial' in sys.argv)
    print('scored',sum(len(g['rows'])-1 for g in result[2]),signature(result[2]))
