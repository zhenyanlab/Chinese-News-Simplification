"""110 版。各阶段用独立的 MySQL 键保存和校验，不覆盖已发布的实验。"""
import sys,subprocess,json
from .experiments import load,catalog,signature
from .db import Store
from .j_data import memo,ROOT
from .process_format import INSTRUCTION
from .publish_h import text,primary
from .eval_cases import cases

def inputs(db):
    with db.connect() as c,c.cursor() as q:
        vs={r['version']:r['digest'] for r in catalog(q)}
        cfg,old=load(q,vs[108])
        meta,groups=load(q,vs[109])
        if vs[109]!='2ae3a06b6d6d034d47a009d909f6fd90950619c3179cdf10099e4c950d62d653' or vs[108]!=meta['demand_report']['base_digest']:raise ValueError('实验来源已更新')
    items=cases(old)
    contexts=[]
    for g,x in zip(groups,items,strict=True):
        if text(g['rows'][0])!=x['source'] or g['id']!=x['id']:raise ValueError('题目错位')
        lines=[y['source'] for y in items if y['title']==x['title']]
        contexts.append((lines,x['line']-1))
    return vs,cfg,items,groups,contexts

def local(db):
    vs,cfg,items,groups,contexts=inputs(db)
    arms={'C':None,**{code:{k:cfg['models'][name][k] for k in ('path','adapter_sha')} for code,name in zip('EFG',['sft','dpo','grpo'])}}
    def key(code):return [vs[109],code,arms[code],contexts,INSTRUCTION]
    def missing():raise LookupError
    pending={}
    results={}
    for code,m in arms.items():
        try:results[code]=memo(db,'full-4b',key(code),missing)
        except LookupError:pending[code]=m
    if pending:
        cmd=[str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-m','backend.compare_gpu']
        with subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            p.stdin.write(json.dumps(dict(arms=pending,inputs=contexts)).encode())
            p.stdin.close()
            for line in p.stdout:
                if line.startswith(b'RESULT '):
                    r=json.loads(line[7:])
                    code=r['code']
                    if code not in pending or len(r['raw'])!=100:raise ValueError('缺失输出')
                    results[code]=memo(db,'full-4b',key(code),lambda:r)
                    print('saved',code,r['tokens'],flush=True)
                else:print(line.decode(errors='replace').strip()[:70],flush=True)
            if p.wait():raise RuntimeError('GPU 进程失败')
    if len(results)!=4 or len({r['sig'] for r in results.values()})!=1:raise ValueError('推理输入不一致')
    return results

if __name__=='__main__':local(Store())
