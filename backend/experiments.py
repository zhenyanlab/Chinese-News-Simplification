"""同一编号可更新，不同编号独立。每次发布都指向不可变的数据、权重和测试快照。"""
import json,hashlib
from fastapi import HTTPException
from pydantic import BaseModel,Field,ConfigDict
from .reports import signature
from .process_format import sha

CURRENT=100
def schema(db):
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS experiment_run (
          digest CHAR(64) PRIMARY KEY, config JSON NOT NULL, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        q.execute("""CREATE TABLE IF NOT EXISTS experiment_item (
          run_sha CHAR(64), kind VARCHAR(12), seq INT, payload JSON NOT NULL,
          PRIMARY KEY(run_sha,kind,seq))""")
        q.execute("""CREATE TABLE IF NOT EXISTS experiment_version (
          version INT PRIMARY KEY, run_sha CHAR(64) NOT NULL, copied_from INT, generation INT NOT NULL)""")
        q.execute("""CREATE TABLE IF NOT EXISTS experiment_history (
          version INT, generation INT, run_sha CHAR(64) NOT NULL, copied_from INT,
          created TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(version,generation))""")
        c.commit()

def catalog(q):
    q.execute('SELECT version,run_sha,copied_from,generation FROM experiment_version ORDER BY version')
    return [dict(version=v,digest=d,copiedFrom=f,generation=n) for v,d,f,n in q.fetchall()]

def advance(q,version,digest,source=None,expected=None):
    if type(version)!=int or not 1<=version<=999999:raise ValueError('版本号无效')
    q.execute('SELECT run_sha,generation FROM experiment_version WHERE version=%s FOR UPDATE',(version,))
    old=q.fetchone()
    if old and source is None and old[0]==digest:return old[1]
    if (old[1] if old else None)!=expected:raise ValueError('目标版本已存在或已更新，请刷新后重试')
    generation=(expected or 0)+1
    if old:q.execute('UPDATE experiment_version SET run_sha=%s,copied_from=%s,generation=%s WHERE version=%s',(digest,source,generation,version))
    else:q.execute('INSERT INTO experiment_version VALUES(%s,%s,%s,%s)',(version,digest,source,generation))
    q.execute('INSERT INTO experiment_history(version,generation,run_sha,copied_from) VALUES(%s,%s,%s,%s)',(version,generation,digest,source))
    return generation

def load(q,digest):
    q.execute('SELECT config FROM experiment_run WHERE digest=%s',(digest,))
    row=q.fetchone()
    if not row:raise ValueError('缺少实验配置')
    config=json.loads(row[0])
    q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='test' ORDER BY seq",(digest,))
    groups=[json.loads(r[0]) for r in q.fetchall()]
    size=100 if config.get('demand_report',{}).get('layout')=='demand100' or config.get('comparison',{}).get('layout')=='all100' else 36
    if len(groups)!=size or signature([config,groups])!=digest:raise ValueError('实验结果不完整')
    return config,groups

def publish(db,version,config,pairs,groups,expected=None):
    if [p['split'] for p in pairs]!=['valid']*20+['train']*100 or config['data_sha']!=sha(json.loads(json.dumps(pairs,sort_keys=True))):
        raise ValueError('训练集或验证集不一致')
    if len(groups)!=36:raise ValueError('测试组数错误')
    codes='ABCEFG' if 'grpo' in config['models'] else 'ABCEF'
    if 'grpo' in config['models']:
        model=config['models']['grpo']
        if model['parent_sha']!=config['models']['sft']['adapter_sha'] or model['data_sha']!=config['data_sha']:
            raise ValueError('GRPO 起点或样本不一致')
    j_model=config['models'].get('nlp_j')
    i_model=config['models'].get('nlp_i')
    h_model=config['models'].get('nlp_h')
    if h_model is not None:
        if 'grpo' not in config['models']:raise ValueError('H 缺少对照组')
        codes+='H'
        if any(len(g['rows'])<len(codes) for g in groups) or signature([g['rows'][len(codes)-1] for g in groups])!=h_model['rows_sha']:
            raise ValueError('H 输出摘要不一致')
    if i_model is not None:
        codes+='I'
        if h_model is None or version<107 or any(len(g['rows'])<8 for g in groups) or signature([g['rows'][7] for g in groups])!=i_model['rows_sha']:
            raise ValueError('I 对照或摘要不符')
    if j_model is not None:
        codes+='J'
        if i_model is None or version<108 or signature([g['rows'][-1] for g in groups])!=j_model['rows_sha']:
            raise ValueError('J 对照或摘要不符')
    for i,g in enumerate(groups,1):
        if g['id']!=i or ''.join(r['code'] for r in g['rows'])!=codes:raise ValueError('错位或缺行')
        for r in g['rows'][1:]:
            if r['code'] in ('H','I','J'):
                from .publish_h import verify_trace,text
                if not r.get('metrics') or not r.get('trace') or r.get('review') or r['trace']['output']!=text(r):
                    raise ValueError('H 记录不完整')
                verify_trace(text(g['rows'][0]),r['trace'])
            elif not r.get('metrics') or not r.get('review'):raise ValueError('评分不完整')
    digest=signature([config,groups])
    with db.connect() as c,c.cursor() as q:
        if j_model is not None:
            from .publish_j import verify_j
            verify_j(q,version,config,groups)
        elif i_model is not None:
            from .publish_i import verify_i
            verify_i(q,version,config,groups)
            q.execute('SELECT run_sha FROM experiment_version WHERE version=%s FOR UPDATE',(version,))
            target=q.fetchone()
            if target and 'nlp_j' in load(q,target[0])[0]['models']:raise ValueError('不可用 I 覆盖 J 实验')
        elif h_model is not None:
            if h_model.get('engine')=='news':
                from .publish_h import verify_news
                verify_news(q,h_model,groups)
            old,original=load(q,h_model['base_digest'])
            if old!=dict(config,models={k:v for k,v in config['models'].items() if k!='nlp_h'}) or original!=[dict(g,rows=g['rows'][:-1]) for g in groups]:
                raise ValueError('H 实验不允许修改既有模型配置和输出')
        n=store_snapshot(q,version,digest,config,pairs,groups,expected)
        c.commit()
    return digest,n

def store_snapshot(q,version,digest,config,pairs,groups,expected):
    q.execute('SELECT digest FROM experiment_run WHERE digest=%s FOR UPDATE',(digest,))
    if not q.fetchone():
        q.execute('INSERT INTO experiment_run(digest,config) VALUES(%s,%s)',(digest,json.dumps(config,ensure_ascii=False)))
        for kind,data in [('sample',pairs),('test',groups)]:
            if not data:continue
            q.executemany('INSERT INTO experiment_item VALUES(%s,%s,%s,%s)',
                [(digest,kind,i,json.dumps(x,ensure_ascii=False)) for i,x in enumerate(data,1)])
    if load(q,digest)!=(config,groups):raise ValueError('写入结果不一致')
    q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(digest,))
    if [json.loads(r[0]) for r in q.fetchall()]!=pairs:raise ValueError('样本写入不一致')
    n=advance(q,version,digest,expected=expected)
    return n

class Copy(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    source:int=Field(ge=1,le=999999)
    version:int=Field(ge=1,le=999999)
    digest:str=Field(pattern='^[a-f0-9]{64}$')
    replaceGeneration:int|None=Field(default=None,ge=1)

def routes(app,db):
    @app.post('/api/experiments')
    def copy(data:Copy):
        if data.source==data.version:raise HTTPException(422,'请选择另一个编号')
        with db.connect() as c,c.cursor() as q:
            q.execute('SELECT version,run_sha FROM experiment_version WHERE version IN (%s,%s) ORDER BY version FOR UPDATE',(data.source,data.version))
            known=dict(q.fetchall())
            if known.get(data.source)!=data.digest:raise HTTPException(409,'来源版本已变化，请刷新')
            try:
                load(q,data.digest)
                n=advance(q,data.version,data.digest,data.source,data.replaceGeneration)
            except ValueError as exc:raise HTTPException(409,str(exc)) from None
            c.commit()
        return dict(version=data.version,generation=n)

def select(q,version):
    choices=catalog(q)
    if version is None:version=str(CURRENT) if any(x['version']==CURRENT for x in choices) else 'original'
    if version=='original':return choices,version,None
    selected=next((x for x in choices if str(x['version'])==version),None)
    if not selected:raise HTTPException(404,'实验版本不存在')
    config,groups=load(q,selected['digest'])
    return choices,version,(config,groups,selected['digest'])
