"""把已验收的配对训练和评测作为完整实验发布。"""
import argparse,hashlib,json,shutil
from .experiments import CURRENT,publish
from .controlled import build
from .control_review import paired
from .quality import attach,fetch
from .reports import schema,signature
from .rescore import verified
from .db import Store
from .process_format import ROOT,folder,sha,INSTRUCTION
from .primary_lex import SHA

def archive(directory,checksum):
    path=directory/'adapter_model.safetensors'
    if hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:raise ValueError('权重不一致')
    dest=ROOT/'weights'/'published'/checksum
    dest.mkdir(parents=True,exist_ok=True)
    for name in ('adapter_config.json','adapter_model.safetensors'):
        target=dest/name
        if not target.exists():shutil.copyfile(directory/name,target)
        if (directory/name).read_bytes()!=target.read_bytes():raise ValueError('权重归档不一致')
    return str(dest.relative_to(ROOT).as_posix())

def release(db,version,expected):
    pairs=build(db,None)
    new,tag=paired(db)
    with db.connect() as c,c.cursor() as q:
        _,v,_,digest=verified(q)
        groups=v['latest']
        attach(q,groups,digest)
        scores=fetch(q,tag,tag)
        q.execute('SELECT objective,payload FROM control_output')
        runs={k:json.loads(r) for k,r in q.fetchall()}
    if not scores or signature([new,runs])!=tag:raise ValueError('配对测试不完整')
    for g,g2 in zip(groups,new,strict=True):
        if g['rows'][0]!=g2['rows'][0]:raise ValueError('原句不一致')
        for j,code,name in [(1,'E','sft'),(2,'F','dpo')]:
            r=g2['rows'][j]
            g['rows'][j+2]=dict(r,review=scores[str(g['id'])+r['code']],code=code,
                                 raw=runs[name]['raw'][g['id']-1])
    config=dict(data_sha=sha(json.loads(json.dumps(pairs,sort_keys=True))),lex_sha=SHA,source=digest,
                evaluation=tag,instruction=INSTRUCTION,models={},test_prompt_sha=runs['sft']['signature'],
                scoring='faith45_vocab25_natural20_brief10',teacher='deepseek-flash')
    for key,r in runs.items():
        meta=r['meta']
        if meta['objective']!=key or meta['data_sha']!=config['data_sha'] or meta['prompt_sha']!=sha(INSTRUCTION):raise ValueError('训练元数据错误')
        path=ROOT/'weights'/('controlled-4b-'+key)
        if json.loads((path/'complete.txt').read_text())!=meta:raise ValueError('输出与权重不匹配')
        config['models'][key]=dict(meta,path=archive(path,meta['adapter_sha']))
    config['parent']=archive(folder(),runs['sft']['meta']['parent_sha'])
    return publish(db,version,config,pairs,groups,expected)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--version',type=int,default=CURRENT)
    p.add_argument('--replace-generation',type=int)
    args=p.parse_args()
    db=Store()
    schema(db)
    print(args.version,release(db,args.version,args.replace_generation))
