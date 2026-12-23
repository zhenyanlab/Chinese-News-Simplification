"""让 103 与 104 分别改写同一批独立检查原句。GPU 只收到原句和权重标识。"""
import json,subprocess
from backend.publish_grpo import prepare
from backend.grpo_reward import Store
from backend.experiments import load,signature
from backend.process_format import ROOT,sha,INSTRUCTION
from backend.semantic_pairs import examples,HOLDOUT

def probe(db):
    vs,cfg,_,_,_,_=prepare(db,104)
    with db.connect() as c,c.cursor() as q:
        before=load(q,vs[103]['digest'])[0]['models']['grpo']
    after=cfg['models']['grpo']
    assert before['prompt_sha']==after['prompt_sha']==sha(INSTRUCTION)
    assert before['data_sha']==after['data_sha'] and before['parent_sha']==after['parent_sha']
    paths=[[before['path'],before['adapter_sha']],['weights/grpo-104-semantic',after['adapter_sha']]]
    inputs=[x['original'] for x in examples(HOLDOUT)]
    key=signature([inputs,paths,INSTRUCTION,'semantic-probe-1'])
    def read():
        with db.connect() as c,c.cursor() as q:
            q.execute("SELECT payload FROM grpo_record WHERE run_id=%s AND stage='semantic_probe' AND batch_id=0",(key,))
            row=q.fetchone()
            if row:return json.loads(row[0])
    if not read():
        out=subprocess.run([str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-m','tests.focus_probe','--gpu'],
            input=json.dumps([paths,inputs]).encode()+b'\n',stdout=subprocess.PIPE,check=True)
        old,new=json.loads(next(line[6:] for line in out.stdout.splitlines() if line.startswith(b'PROBE ')))
        if len(old)!=24 or len(new)!=24 or not all(old+new):raise ValueError('输出不完整')
        value=dict(paths=paths,inputs=inputs,old=old,new=new)
        with db.connect() as c,c.cursor() as q:
            q.execute("INSERT INTO grpo_record VALUES(%s,'semantic_probe',0,%s)",(key,json.dumps(value,ensure_ascii=False)))
            c.commit()
    value=read()
    assert value['paths']==paths and value['inputs']==inputs
    print('key',key)
    for i,(a,b,c) in enumerate(zip(inputs,value['old'],value['new'],strict=True),1):
        print(i,a,b,c,sep=' | ')

if __name__=='__main__':probe(Store())
