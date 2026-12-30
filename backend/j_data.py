"""从固定 I 快照读取同一批目标词。两个实验分支仅在生成前提供的提示上不同。"""
import json,subprocess,re
from .i_cache import PROMPT,clean,targets
from .fetch_qlora import REVS
from .publish_h import ROOT
from .h_wordnet import synonyms
from .nlp_h import simple
from .reports import signature
from .experiments import catalog,load

GUIDE=PROMPT+"""
输入的 primary 是从真实小学词表中检索的参考词，phrases 是由表内词组成的表达。检索结果中有反义词、相关词和其他词义，均未验证。只选放回原句语义相同且更简单的词，优先选用表内词或由它们组成的短语。也可另提更合适的简单说法。没有合适的就返回空列表。"""

def gpu(module,data):
    return json.loads(subprocess.check_output([str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-m','backend.'+module],
                      cwd=ROOT,input=json.dumps(data).encode(),timeout=1200))

def memo(db,stage,identity,run):
    k=signature([stage,identity])
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS j_local_cache(
        digest CHAR(64) PRIMARY KEY,stage VARCHAR(30) NOT NULL,payload JSON NOT NULL,
        checksum CHAR(64) NOT NULL,created TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB""")
        q.execute('SELECT GET_LOCK(%s,300)',(k,))
        if q.fetchone()!=(1,):raise RuntimeError('本地推理繁忙')
        try:
            q.execute('SELECT stage,payload,checksum FROM j_local_cache WHERE digest=%s',(k,))
            record=q.fetchone()
            if record:
                result=json.loads(record[1])
                if record[0]!=stage or signature([k,result])!=record[2]:raise ValueError('缓存校验失败')
                print('cache hit',stage,flush=True)
                return result
            result=run()
            q.execute('INSERT INTO j_local_cache(digest,stage,payload,checksum) VALUES(%s,%s,%s,%s)',
                      (k,stage,json.dumps(result,ensure_ascii=False),signature([k,result])))
            c.commit()
            return result
        finally:
            q.execute('SELECT RELEASE_LOCK(%s)',(k,))
            q.fetchone()

def source(db):
    with db.connect() as c,c.cursor() as q:
        versions={v['version']:v['digest'] for v in catalog(q)}
        digest=versions[107]
        cfg,gs=load(q,digest)
        if 'nlp_i' not in cfg['models'] or 'nlp_j' in cfg['models']:raise ValueError('缺少 I 对照')
        q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(digest,))
        return versions,cfg,gs,[json.loads(x[0]) for x in q.fetchall()]

def prepare(groups,*,wordnet=True):
    plans=[]
    for g in groups:
        h,i=[r['trace'] for r in g['rows'][-2:]]
        hs={(x['start'],x['end']):x for x in h['steps']}
        steps=[]
        for x,r in zip(targets(h),i['steps'],strict=True):
            if x['key']!=r['key']:raise ValueError('原词错位')
            old=x['old']
            base=hs.get((x['start'],x['end']),{})
            lex=[c['word'] for c in base.get('choices',[]) if c.get('origin')!='词网']
            wn=[w for w in (synonyms(old,x['pos']) if wordnet else ()) if re.fullmatch('[一-鿿]{1,5}',w)]
            steps.append(dict(**x,lex=lex,wn=wn,plain=dict(words=r['words'],sense=r['sense'])))
        plans.append(dict(source=h['source'],tokens=h['tokens'],news=h.get('engine')=='news',steps=steps))
    return plans

def guided(db,plans,lib,worker=gpu):
    flat=[r for t in plans for r in t['steps']]
    items=[]
    subset=[]
    for r in flat:
        pool=list(dict.fromkeys(r['lex'] or r['wn']))
        primary=[w for w in pool if w in lib][:10]
        phrases=[w for w in pool if w not in lib and simple(w,lib)][:6]
        r.update(primary=primary,phrases=phrases)
        if primary or phrases:
            items.append(dict(**r['info'],primary=primary,phrases=phrases))
            subset.append(r)
        else:
            r['guided']=r['plain']
    def infer():
        raw=worker('i_qwen',dict(prompt=GUIDE,items=items))
        return [clean(x,a) for x,a in zip(items,raw,strict=True)]
    out=memo(db,'guided',[REVS['4b'],GUIDE,items],infer)
    for r,a in zip(subset,out,strict=True):r['guided']=a
    return plans
