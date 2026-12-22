"""专项 GRPO 语料。Markdown 只作导入导出，训练从 MySQL 读取已核验的样本。"""
import json,sys
from .grpo_reward import Store,primary,sha,source,score,hard_error,client,norm
from .replace_reward import replacements
from tests.process_inputs import CASES

def parse_doc(lines):
    result=[]
    for row in lines:
        if not row.startswith('| '):continue
        seq,category,original,chosen,targets=map(str.strip,row.strip().strip('|').split('|'))
        if seq=='编号':continue
        if int(seq)!=len(result)+1:raise ValueError('编号错位')
        result.append(dict(category=category,original=original,chosen=chosen,
            targets=[v.split(' → ') for v in targets.split('、')],split='train',kind='lexical',author='Codex'))
    if len(result)!=100:raise ValueError('缺少训练句')
    for i in range(0,len(result),2):
        pair=result[i:i+2]
        if pair[0]['category']!=pair[1]['category']:raise ValueError('跨篇配对')
        context=[r['original'] for r in pair]
        for j,r in enumerate(pair,1):r.update(doc=sha(context),lines=context,sentence=j)
    return json.loads(json.dumps(result,sort_keys=True))

def validate(rows,previous,lib):
    blocked={norm(a[i]) for a,i in CASES}
    blocked.update(norm(s) for r in previous for s in [*r['lines'],r['chosen']])
    if len(rows)!=100 or len({norm(x['chosen']) for x in rows})!=100:raise ValueError('数量或答案重复')
    for i,x in enumerate(rows):
        a,b=x['original'],x['chosen']
        pair=[r['original'] for r in rows[i//2*2:i//2*2+2]]
        if (x['split']!='train' or x['lines']!=pair or x['sentence']!=i%2+1 or x['doc']!=sha(pair)
           or not norm(a) or norm(a) in blocked or norm(b) in blocked or hard_error(x,b)):
            raise ValueError(f'第{i+1}句重复、格式或上下文错误')
        blocked.update((norm(a),norm(b)))
        m=dict(ok=True,swaps=[{'from':s,'to':t} for s,t in x['targets']])
        if not x['targets'] or replacements(x,b,m,lib)!=x['targets']:raise ValueError(f'第{i+1}句替换无效')
    print('verified',len(rows),'targets',sum(len(r['targets']) for r in rows),
          'unique',len({s for r in rows for s,t in r['targets']}),flush=True)

def read_focus(db,previous,lib):
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT corpus_sha,seq,payload FROM focus_example WHERE version=103 ORDER BY seq')
        data=q.fetchall()
    rows=json.loads(json.dumps([json.loads(v) for _,_,v in data],sort_keys=True))
    if [i for _,i,_ in data]!=list(range(1,101)) or {k for k,_,_ in data}!={sha(rows)}:raise ValueError('专项数据损坏')
    validate(rows,previous,lib)
    return previous[:20]+rows

def ingest(db,rows,ask):
    prev=source(db)[3]
    lib=primary(db)
    validate(rows,prev,lib)
    # 用原句本身作对照，避免把待检答案同时作为标准答案交给教师。
    from .grpo_reward import SYSTEM
    keys=[sha([SYSTEM['grpo'],x]) for x in rows]
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS focus_verdict (
           input_sha CHAR(64) PRIMARY KEY, verdict JSON NOT NULL)""")
        q.execute('SELECT input_sha,verdict FROM focus_verdict')
        cache={k:json.loads(v) for k,v in q.fetchall()}
        todo=[(k,x) for k,x in zip(keys,rows) if k not in cache]
        if todo:
            results=score([(dict(x,chosen=x['original']),x['chosen']) for k,x in todo],ask,lib)
            for (k,_),(_,v) in zip(todo,results,strict=True):
                cache[k]=v
                q.execute('INSERT INTO focus_verdict VALUES(%s,%s)',(k,json.dumps(v,ensure_ascii=False)))
        c.commit()
    scored=[(None,cache[k]) for k in keys]
    bad=[]
    for i,(_,v) in enumerate(scored):
        if v.get('faith',0)<4 or v.get('read',0)<3:
            print(i+1,rows[i]['chosen'],v)
            bad.append(i+1)
    if bad:raise ValueError('参考句待修订')
    key=sha(rows)
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS focus_example (
           version INT, corpus_sha CHAR(64), seq INT, payload JSON NOT NULL, verdict JSON NOT NULL,
           PRIMARY KEY(version,seq))""")
        q.execute('SELECT DISTINCT corpus_sha FROM focus_example WHERE version=103 FOR UPDATE')
        prior=q.fetchall()
        if prior and {k for k, in prior}!={key}:raise ValueError('已有不同的语料')
        if not prior:
            q.executemany('INSERT INTO focus_example VALUES(103,%s,%s,%s,%s)',
                [(key,i,json.dumps(x,ensure_ascii=False),json.dumps(v,ensure_ascii=False))
                 for i,(x,(_,v)) in enumerate(zip(rows,scored,strict=True),1)])
        c.commit()
    if read_focus(db,prev,lib)[20:]!=rows:raise ValueError('语料回读不一致')
    print('PASS',key)

if __name__=='__main__':
    from pathlib import Path
    ingest(Store(),parse_doc(Path(sys.argv[1]).read_text(encoding='utf8').splitlines()),client(sys.stdin.readline().strip()))
