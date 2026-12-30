"""批量生成 H 行或分析任意输入。数据库、分词、BERT 分别使用隔离的 Python 环境。"""
import argparse,json,subprocess,sys,hashlib,math
from pathlib import Path
from .db import Store
from .experiments import catalog,load,publish
from .reports import signature
from .report_metrics import analyse
from .primary_lex import read
from .core import validate,sentences,prepare
from .fetch_nlp import MODELS,ROOT as WEIGHTS
from .nlp_h import MIN_COS,LEX,syntax

ROOT=Path(__file__).resolve().parents[1]

def primary(db):
    lib={k:(1,) for k,v in read(db).items() if min(v)<=3}
    if len(lib)!=11677:raise ValueError('小学词表不完整')
    return lib

def predict(texts,lib,news=False):
    if not texts or len(texts)>100 or any(not s.strip() or len(s)>400 for s in texts):
        raise ValueError('每次 1 至 100 句，每句 1 至 400 字')
    proc=subprocess.run([str(ROOT/'.venv-h/Scripts/python.exe'),'-X','utf8','-m','backend.h_news' if news else 'backend.nlp_h'],
        input=json.dumps(dict(texts=texts,lib=sorted(lib))).encode(),stdout=subprocess.PIPE,
        cwd=ROOT,check=True,timeout=300)
    return json.loads(proc.stdout)

def text(row):
    return ''.join(w for w,_ in row['parts'])

def verify_trace(src,t):
    if not t.get('tokens') or t['source']!=src or not t.get('output','').strip():
        raise ValueError('H 原文错位或输出不完整')
    cursor=0
    for token in t['tokens']:
        a,b=token['start'],token['end']
        if not (cursor<=a<b<=len(src)) or src[cursor:a].strip() or src[a:b]!=token['word'] or not 0<=token['head']<=len(t['tokens']):
            raise ValueError('H 分词位置错误')
        cursor=b
    if src[cursor:].strip():raise ValueError('H 分词遗漏')
    cursor=0
    for step in t['steps']:
        a,b=step['start'],step['end']
        if not cursor<=a<b<=len(src) or src[a:b]!=step['old']:raise ValueError('H 替换错位')
        if any(not math.isfinite(c['cos']) or abs(c['cos'])>1.001 for c in step['choices']):raise ValueError('相似度越界')
        if step['chosen'] and not any(c['word']==step['chosen'] and c['cos']>=MIN_COS and not c.get('reject') for c in step['choices']):
            raise ValueError('H 候选缺少依据')
        cursor=b
    replay=syntax
    if t.get('engine')=='news':
        from .h_news import syntax as replay
        for r in t['steps']:
            for c in r['choices']:
                if not 0<=c['mlm']<=1:raise ValueError('掩码预测分值越界')
                if r['chosen']==c['word'] and c['origin']=='词网' and not c['predicted']:
                    raise ValueError('词网替换缺少掩码支持')
    lexical,result,rule=replay(src,t['tokens'],t['steps'])
    if t.get('engine')=='news' and t['rule']=='N9 · 组合后增加词库外词，撤销句法变换':
        result,rule=lexical,t['rule']
    if (lexical,result,rule)!=(t['lexical'],t['output'],t['rule']):raise ValueError('H 规则重放不一致')

def generate(texts,lib,worker=predict):
    traces=worker(texts,lib)
    if len(traces)!=len(texts):raise ValueError('H 句数不一致')
    rows=[]
    for src,t in zip(texts,traces,strict=True):
        verify_trace(src,t)
        result=t['output']
        issues=validate(src,result,[])
        if issues:raise ValueError('H 校验失败：'+'；'.join(issues))
        protected=src
        if t.get('engine')=='news':
            from .h_news import NEG,outside
            if outside(result,lib)>outside(src,lib):raise ValueError('新增词库外负担')
            for r in reversed(t['steps']):
                if r['old'] in NEG and r['chosen']:
                    if not r['chosen'].startswith('没'):raise ValueError('否定丢失')
                elif not (r['old']=='这一' and r['chosen']=='这个'):continue
                protected=protected[:r['start']]+protected[r['end']:]
        if any(result.count(v['word'])<protected.count(v['word']) for v in t['tokens'] if v['locked']):
            raise ValueError('保护内容改变')
        parts,metrics=analyse('H',result,src,lib)
        rows.append(dict(code='H',parts=parts,metrics=metrics,trace=t))
    return rows

def metadata():
    files=['nlp_h.py','h_bert.py']
    hashes={n:hashlib.sha256((ROOT/'backend'/n).read_bytes()).hexdigest() for n in files}
    weights={}
    for name in MODELS:
        with (WEIGHTS/name/'model.safetensors').open('rb') as h:
            weights[name]=hashlib.file_digest(h,'sha256').hexdigest()
    return dict(revisions=MODELS,weights=weights,code=hashes,threshold=MIN_COS,dict_size=len(LEX))

def attach(config,groups,rows,base,meta):
    if 'nlp_h' in config['models'] or len(rows)!=len(groups):raise ValueError('来源已包含 H 或数量错位')
    for g,h in zip(groups,rows,strict=True):
        verify_trace(text(g['rows'][0]),h['trace'])
        if h['trace']['output']!=text(h):raise ValueError('H 输出错位')
        g['rows'].append(h)
    config['models']['nlp_h']=dict(meta,base_digest=base,rows_sha=signature(rows))

def build(db,source=104,version=105,replace=None):
    if source==version or not (105<=version<=999999):raise ValueError('目标须为独立的新实验号，且不小于 105')
    with db.connect() as c,c.cursor() as q:
        index={x['version']:x for x in catalog(q)}
        src=index.get(source)
        if not src:raise ValueError('来源版本不存在')
        old=index.get(version)
        if old:
            prev,_=load(q,old['digest'])
            if prev['models'].get('nlp_h',{}).get('previous_digest') or prev['models'].get('nlp_h',{}).get('base_digest')!=src['digest']:
                raise ValueError('目标已属于其他实验')
        base=src['digest']
        cfg,groups=load(q,base)
        if 'nlp_h' in cfg['models'] or 'grpo' not in cfg['models']:raise ValueError('请选择有 G 行且尚无 H 行的来源')
        q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(base,))
        pairs=[json.loads(r[0]) for r in q.fetchall()]
    lib=primary(db)
    rows=generate([text(g['rows'][0]) for g in groups],lib)
    attach(cfg,groups,rows,base,metadata())
    digest,n=publish(db,version,cfg,pairs,groups,expected=replace)
    with db.connect() as c,c.cursor() as q:
        reread=load(q,digest)
        if reread!=(cfg,groups) or load(q,base)[1]!=[dict(g,rows=g['rows'][:-1]) for g in groups]:
            raise ValueError('发布后复核失败')
    print(version,digest,'generation',n,'changed',sum(not r['metrics']['difference']==0 for r in rows),
          'swaps',sum(bool(a['chosen']) for r in rows for a in r['trace']['steps']))
    return rows

def news_predict(texts,lib):
    return predict(texts,lib,news=True)

# 固定测试库按篇目标识题材。生成器仅接收新闻正文和词表。
NEWS_TITLES={'轮渡停航','小区充电桩','科学馆预约','阅览室维修','运动会安排','报名与退款','渡船靠岸'}

def verify_news(q,h_model,groups):
    q.execute('SELECT run_sha FROM experiment_version WHERE version=105 FOR UPDATE')
    if q.fetchone()!=(h_model['previous_digest'],):raise ValueError('105 对照已变化，请重新生成')
    prior,old=load(q,h_model['previous_digest'])
    if prior['models']['nlp_h']['base_digest']!=h_model['base_digest']:raise ValueError('来源不一致')
    for g,previous in zip(groups,old,strict=True):
        if g['title'] not in NEWS_TITLES:
            if g!=previous:raise ValueError('非新闻结果被修改')
            continue
        r=g['rows'][-1]
        before=previous['rows'][-1]
        if r['trace'].get('engine')!='news' or r.get('prior')!=dict(output=text(before),metrics=before['metrics']):
            raise ValueError('新闻对照内容不一致')

def build_news(db,source=104,version=106,replace=None):
    from .h_wordnet import FILES,REV
    if version<106 or version==source:raise ValueError('新闻组必须独立发布')
    with db.connect() as conn,conn.cursor() as q:
        versions={v['version']:v for v in catalog(q)}
        digest=versions[105]['digest']
        cfg,groups=load(q,digest)
        base=versions[source]['digest']
        prior=cfg['models'].pop('nlp_h')
        if prior['base_digest']!=base:raise ValueError('105 的来源与指定对照不符')
        if version in versions:
            prev,_=load(q,versions[version]['digest'])
            if 'nlp_i' in prev['models'] or prev['models'].get('nlp_h',{}).get('previous_digest')!=digest:
                raise ValueError('目标编号已有其他实验')
        q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(digest,))
        pairs=[json.loads(x[0]) for x in q.fetchall()]
    rows=[g['rows'].pop() for g in groups]
    selected=[i for i,g in enumerate(groups) if g['title'] in NEWS_TITLES]
    if len(selected)!=14:raise ValueError('未找到 14 条新闻原文')
    lib=primary(db)
    updated=generate([text(groups[i]['rows'][0]) for i in selected],lib,worker=news_predict)
    for i,h in zip(selected,updated,strict=True):
        h['prior']=dict(output=text(rows[i]),metrics=rows[i]['metrics'])
        rows[i]=h
    meta=metadata()
    meta.update(previous_digest=digest,engine='news',cow=REV,cow_files=FILES,news_count=len(selected))
    meta['code'].update({f:hashlib.sha256((ROOT/'backend'/f).read_bytes()).hexdigest()
                         for f in ['h_news.py','news_bert.py','h_wordnet.py']})
    attach(cfg,groups,rows,base,meta)
    new,n=publish(db,version,cfg,pairs,groups,expected=replace)
    with db.connect() as conn,conn.cursor() as q:
        if load(q,new)!=(cfg,groups) or next(v['digest'] for v in catalog(q) if v['version']==105)!=digest:
            raise ValueError('新闻组发布复核失败')
    print(version,new,'generation',n,'news',len(updated))
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=int,default=104)
    p.add_argument('--version',type=int)
    p.add_argument('--replace-generation',type=int)
    p.add_argument('--stdin',action='store_true',help='从标准输入读新稿，不发布')
    p.add_argument('--details',action='store_true')
    p.add_argument('--news',action='store_true',help='105 基线上仅更新新闻 H 行')
    args=p.parse_args()
    db=Store()
    if args.version is None:args.version=106 if args.news else 105
    if args.stdin:
        texts=sentences(prepare(sys.stdin.read().strip()))
        rows=generate(texts,primary(db),worker=news_predict if args.news else predict)
    elif args.news:
        rows=build_news(db,args.source,args.version,args.replace_generation)
    else:
        rows=build(db,args.source,args.version,args.replace_generation)
    for i,r in enumerate(rows,1):
        t=r['trace']
        print(f"A{i}  {t['source']}\nH{i}  {t['output']}\n{t['rule']}")
        if args.details:print(json.dumps(r,ensure_ascii=False))

if __name__=='__main__':main()
