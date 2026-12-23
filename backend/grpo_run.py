"""由后端独立管理 GRPO 采样、在线打分和实验记录。"""
import sys,subprocess,json
from .grpo_reward import ROOT,Store,score,source,client,primary,SYSTEM,sha,calibrate

def stored_meta(v):
    # MySQL JSON 会对个别 double 做末位舍入。只规范化遥测值，原精度留在 complete.txt。
    if isinstance(v,dict):return {k:stored_meta(x) for k,x in v.items()}
    if isinstance(v,list):return list(map(stored_meta,v))
    return round(v,10) if type(v)==float else v

from .replace_reward import BONUS,augmented,preflight
from .calibration import benchmark,calibrated

def grpo_source(db,version):
    vs,cfg,groups,pairs=source(db)
    if version in (103,104):
        from .focus import read_focus
        pairs=read_focus(db,pairs,primary(db))
        cfg['data_sha']=sha(pairs)
    return vs,cfg,groups,pairs

def training_job(cfg,pairs,version):
    job=dict(parent=cfg['models']['sft'],pairs=pairs,signature=cfg['test_prompt_sha'])
    if version==101:return job,sha([job,SYSTEM['grpo'],'grpo-pilot'])
    if version not in (102,103,104):raise ValueError('未知训练方案')
    job['version']=version
    if version in (103,104):job['training_sha']=sha(pairs)
    stage='grpo_semantic' if version==104 else 'grpo'
    return job,sha([job,SYSTEM[stage],SYSTEM['lex_align'],BONUS,'alignment-v1'])

def main(db,ask,version=101):
    vs,cfg,_,pairs=grpo_source(db,version)
    if version in (102,103,104) and version in vs:raise ValueError(f'{version} 已发布，拒绝覆盖')
    lib=primary(db)
    from .report_metrics import tokenizer
    tokenizer()
    job,ident=training_job(cfg,pairs,version)
    scorer=augmented if version in (102,103,104) else score
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS grpo_record (
         run_id CHAR(64), stage VARCHAR(16), batch_id INT, payload JSON NOT NULL,
         PRIMARY KEY(run_id,stage,batch_id))""")
        c.commit()
    def record(stage,batch,result=None):
        with db.connect() as c,c.cursor() as q:
            if result is not None:
                q.execute('INSERT IGNORE INTO grpo_record VALUES(%s,%s,%s,%s)',(ident,stage,batch,json.dumps(result,ensure_ascii=False)))
            q.execute('SELECT payload FROM grpo_record WHERE run_id=%s AND stage=%s AND batch_id=%s',(ident,stage,batch))
            row=q.fetchone()
            value=json.loads(row[0]) if row else None
            if result is not None and value!=result:raise ValueError('已记录的样本不同')
            c.commit()
            return value
    if version==104:
        verified=benchmark(db,ask)
        record('calibration',0,verified)
        ask=calibrated(ask)
        print('semantic holdout',verified['held_new'],flush=True)
    if record('test',0):print('already complete',ident);return
    if version==101 and (vs[101]['digest']!=vs[100]['digest'] or vs[101]['generation']!=1):raise ValueError('101 已变更')
    if version in (102,103,104) and not record('lex_check',0):record('lex_check',0,preflight(ask,lib))
    if not record('preflight',0):record('preflight',0,[list(v) for v in calibrate(pairs,ask,lib)])
    print('run',ident,flush=True)
    with subprocess.Popen([str(ROOT/'.qlora/Scripts/python.exe'),'-u','-X','utf8','-m','backend.grpo_gpu'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=ROOT) as p:
        def send(data):
            p.stdin.write(json.dumps(data,sort_keys=True).encode()+b'\n');p.stdin.flush()
        send(job)
        result=None
        try:
            for line in p.stdout:
                if not line.startswith(b'EVENT '):
                    print(line.decode().strip(),flush=True)
                    continue
                event=json.loads(line[6:])
                if event['tag']=='test':result=event;continue
                rows,stage,batch=event['rows'],event['stage'],event['batch']
                if any((x['i']<20)!=(stage!='train') for x in rows):raise ValueError('样本泄漏')
                old=record(stage,batch)
                if old is None:
                    verdicts=scorer([(pairs[x['i']],x['text'] if x['complete'] else '') for x in rows],ask,lib)
                    old=record(stage,batch,dict(rows=rows,scores=[list(v) for v in verdicts]))
                if old['rows']!=rows:raise ValueError('重放采样与原批次不一致')
                send([r for r,v in old['scores']])
        finally:
            p.stdin.close()
        if p.wait() or not result:raise RuntimeError('GPU 未完成')
        assert sorted(x['i'] for b in range(13) for x in record('train',b)['rows'])==[i for i in range(20,120) for _ in range(4)]
        assert all(len(record(k,-1)['rows'])==20 for k in ('before','after'))
        result['meta']=stored_meta(result['meta'])
        record('test',0,result)
        print('completed',ident)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--version',type=int,choices=(101,102,103,104),default=101)
    main(Store(),client(sys.stdin.readline().strip()),parser.parse_args().version)
