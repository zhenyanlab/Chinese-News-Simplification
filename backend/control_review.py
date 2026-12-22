"""读取配对实验的真实生成，使用网页同口径评分。"""
import json,sys
from .quality import jobs,assess,publish,client,adjudicate,Store,verified,signature,read,measure,fetch
from .report_metrics import analyse
from .process_format import ROOT,parse
from tests.process_inputs import CASES

def paired(db):
    with db.connect() as c,c.cursor() as q:
        _,v,_,_=verified(q)
        q.execute('SELECT objective,payload FROM control_output')
        runs={k:json.loads(r) for k,r in q.fetchall()}
    if set(runs)!={'sft','dpo'}:raise ValueError('缺少实验组')
    for field in ['data_sha','parent_sha','prompt_sha','batch','seed','lr','revision']:
        if runs['sft']['meta'][field]!=runs['dpo']['meta'][field]:raise ValueError(field)
    if runs['sft']['signature']!=runs['dpo']['signature']:raise ValueError('测试提示不符')
    primary={w:(1,) for w,lv in read(db).items() if min(lv)<=3}
    groups=v['latest']
    for i,(g,(a,j)) in enumerate(zip(groups,CASES,strict=True)):
        if ''.join(w for w,_ in g['rows'][0]['parts'])!=a[j]:raise ValueError('原句不符')
        g['rows']=g['rows'][:1]
        for code,name in [('S','sft'),('D','dpo')]:
            body,_,fmt=parse(runs[name]['raw'][i])
            if fmt!='仅改写':raise ValueError('格式异常')
            parts,m=analyse(code,body,a[j],primary)
            g['rows'].append(dict(code=code,parts=parts,metrics=m))
    return groups,signature([groups,runs])

if __name__=='__main__':
    db=Store()
    groups,digest=paired(db)
    items=jobs(groups)
    reviews=assess(db,items,client(sys.stdin.readline().strip()) if '--judge' in sys.argv else None)
    if '--publish' in sys.argv:
        checked=adjudicate(db,items,reviews)
        out=publish(db,digest,digest,groups,checked)
        print('saved',len(out))
    else:
        for k,r in reviews.items():
            if r['faith']<4:print(k,r['faith'],r['why'])
