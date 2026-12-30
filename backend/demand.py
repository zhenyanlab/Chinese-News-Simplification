"""实时查词。先试人工词典，只有缺口才请求本机的生成模型。"""
import atexit,json,threading,subprocess,math,time,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from pydantic import BaseModel,Field
from typing import Literal
from .nlp_h import LEX,LOCK,simple
from .h_news import PHRASES,fit,quoted,outside
from .i_cache import PROMPT,clean
from .i_engine import guard
from .reports import signature
from .primary_lex import SHA,check
from .fetch_qlora import REVS
from .core import prepare

ROOT=Path(__file__).resolve().parents[1]
GUIDE=PROMPT+' primary 是 BERT 从真实小学词表中选出的搭配提示。它们可能都不同义，请只保留在原句中可直接替换的同义表达。可以自己另想更简单的短语。如果无法保留意思，请给空列表。'
EDITION=signature([GUIDE,REVS['4b'],SHA]+[(ROOT/'backend'/f).read_text('utf8') for f in
    ('demand.py','demand_worker.py','nlp_h.py','h_news.py','i_engine.py','i_qwen.py')])

def instance(db):
    import contextlib,socket
    try:
        with socket.create_connection(('127.0.0.1',db.port),timeout=5):pass
    except ConnectionRefusedError:return db.server()
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT @@datadir')
        if Path(q.fetchone()[0]).resolve()!=db.data.resolve():raise ValueError('MySQL 实例目录不匹配')
    return contextlib.nullcontext(db)

class Worker:
    def __init__(self,venv):
        self.exe=ROOT/venv/'Scripts/python.exe'
        self.proc=self.timer=None
        self.lock=threading.RLock()
        atexit.register(self.close)
    def close(self):
        with self.lock:
            if self.timer:self.timer.cancel()
            if self.proc:
                self.proc.stdin.close()
                try:self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
                self.proc.stdout.close()
                self.proc=None
    def ask(self,task):
        with self.lock:
            if self.timer:self.timer.cancel()
            if self.proc is None or self.proc.poll() is not None:
                self.close()
                self.proc=subprocess.Popen([str(self.exe),'-u','-X','utf8','-m','backend.demand_worker'],
                    cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf8')
            try:
                self.proc.stdin.write(json.dumps(task)+'\n')
                self.proc.stdin.flush()
                with ThreadPoolExecutor(max_workers=1) as reader:
                    future=reader.submit(self.proc.stdout.readline)
                    try:line=future.result(timeout=150)
                    except TimeoutError:
                        self.proc.kill()
                        raise
                data=json.loads(line)
                if 'error' in data:raise RuntimeError('本地模型失败 '+data['error'])
            except Exception:
                self.close()
                raise
            self.timer=threading.Timer(180,self.close)
            self.timer.daemon=True
            self.timer.start()
            return data['result']

class Query(BaseModel):
    text:str=Field(min_length=1,max_length=240)
    word:str=Field(default='',max_length=8,pattern='^[一-鿿]*$')
    offset:int|None=Field(default=None,ge=0,le=239)
    domain:Literal['新闻','古诗文']='新闻'
    model_config={'extra':'forbid','strict':True}

def lexicon(q):
    q.execute('SELECT term,stages FROM compulsory_lex WHERE edition=%s',(SHA,))
    levels={w:json.loads(v) for w,v in q.fetchall()}
    check(levels)
    return {w for w,v in levels.items() if min(v)<=3}

def targets(query,tokens,lib):
    s=query.text
    spans=quoted(s)
    rows=[]
    seen=0
    for i,t in enumerate(tokens):
        a=t['start']
        if a<seen:continue
        b=t['end']
        if query.word:
            if not s.startswith(query.word,a) or query.offset not in (None,a):continue
            b=a+len(query.word)
            if not any(v['end']==b for v in tokens[i:]):continue
        else:
            for v in reversed(tokens[i:i+4]):
                if s[a:v['end']] in PHRASES or s[a:v['end']] in LEX:
                    b=v['end'];break
        old=s[a:b]
        if not re.fullmatch('[一-鿿]{1,8}',old) or old in LOCK:continue
        if any(a<y and x<b for x,y in spans):continue
        if any(v['locked'] and v['start']<b and v['end']>a for v in tokens):continue
        pos=t['pos']
        entry=PHRASES.get(old) or LEX.get(old)
        if entry:
            if pos not in entry[0]:continue
            pool=fit(old,s[:a],s[b:],entry[1])
            if not pool:continue
        else:
            if not query.word and (old in lib or pos not in ('v','a','i','z','d') or
                    (query.domain=='新闻' and len(old)<2)):continue
            pool=[]
        rows.append(dict(old=old,start=a,end=b,pos=pos,pool=list(pool)))
        seen=b
    if query.word and not rows:raise ValueError('未匹配完整词位，或该词受专名、引文、数字或搭配规则保护。')
    if len(rows)>12:raise ValueError('超过 12 个目标词，请缩短原文或指定词语。')
    return rows

def evaluate(query,rows,lib,ask):
    s=query.text
    pending=[]
    for r in rows:
        a,b=r['start'],r['end']
        for w in r['pool']:
            reason=guard(s,dict(r,extra=False,sense=r.get('sense','')),w)
            preview=s[:a]+w+s[b:]
            if not reason and not simple(w,lib):reason='无法由小学词组成'
            if not reason and outside(preview,lib)>outside(s,lib):reason='词库外负担增加'
            if reason:r['excluded'].append([w,reason])
            else:pending.append((r,w,preview))
    if pending:
        scores=ask(dict(op='bert',jobs=[[s,r['start'],r['end'],w] for r,w,_ in pending]))
        for (r,w,preview),score in zip(pending,scores,strict=True):
            if not math.isfinite(score) or abs(score)>1.001:raise RuntimeError('BERT 分值异常')
            if score < (.56 if r['origin']=='词典' else .72):
                r['excluded'].append([w,'上下文相似度不足'])
            else:r['choices'].append(dict(word=w,score=score,exact=w in lib,preview=preview))
    for r in rows:r['choices'].sort(key=lambda x:-x['score'])

def compute(query,rows,lib,ask,load_cached):
    for r in rows:r.update(origin='词典',choices=[],excluded=[])
    evaluate(query,rows,lib,ask)
    missing=[]
    for r in rows:
        if r['choices']:continue
        r['key']=signature([EDITION,query.text,query.domain,r['start'],r['old'],r['pos']])
        cached=load_cached(r['key'])
        if cached is not None:
            r.update(cached,origin='缓存')
        else:missing.append(r)
    if missing:
        items=[dict(sentence=query.text,start=r['start'],old=r['old'],pos=r['pos'],domain=query.domain) for r in missing]
        words={str(n):sorted(w for w in lib if len(w)==n) for n in (1,2)}
        result=ask(dict(op='generate',items=items,primary=words,prompt=GUIDE))
        for item,r,x in zip(items,missing,result,strict=True):
            answer=clean(item,x)
            if any(w not in lib for w in x['primary']):raise RuntimeError('参考词不在小学词表')
            r.update(origin='本地 Qwen',pool=answer['words'],sense=answer['sense'],hints=x['primary'])
        evaluate(query,missing,lib,ask)
    return dict(text=query.text,domain=query.domain,word=query.word,offset=query.offset,rows=rows,calls=int(bool(missing)),generated=len(missing))

def tables(q):
    for name in ('live_syn_result','live_syn_cache'):
        q.execute(f"""CREATE TABLE IF NOT EXISTS {name} (
          id CHAR(64) PRIMARY KEY, payload JSON NOT NULL, checksum CHAR(64) NOT NULL,
          created TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB""")

def get(q,key,cache=False):
    table='live_syn_cache' if cache else 'live_syn_result'
    q.execute(f'SELECT payload,checksum FROM {table} WHERE id=%s',(key,))
    row=q.fetchone()
    if not row:return None
    item=json.loads(row[0])
    if signature([key,item])!=row[1]:raise RuntimeError('结果校验失败')
    return item

def save(q,key,item,cache=False):
    table='live_syn_cache' if cache else 'live_syn_result'
    q.execute(f'INSERT INTO {table}(id,payload,checksum) VALUES(%s,%s,%s)',
              (key,json.dumps(item,ensure_ascii=False),signature([key,item])))

def routes(app,db,nlp=None,gpu=None,read_lib=lexicon):
    nlp=nlp or Worker('.venv-h').ask
    gpu=gpu or Worker('.qlora').ask
    lock=threading.Lock()
    @app.get('/api/words/{key}')
    def saved(key:str):
        if not re.fullmatch('[0-9a-f]{64}',key):raise HTTPException(404,'查词记录不存在')
        with db.connect() as c,c.cursor() as q:
            tables(q)
            item=get(q,key)
            if not item:raise HTTPException(404,'查词记录不存在')
            return item
    @app.post('/api/words')
    def search(x:Query):
        try:
            s=prepare(x.text)
            if x.word and (x.word not in s or (x.offset is not None and not s.startswith(x.word,x.offset))):
                raise ValueError('目标词与原文不匹配')
            x=x.model_copy(update=dict(text=s))
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        start=time.monotonic()
        try:
            with lock,db.connect() as c,c.cursor() as q:
                tables(q)
                lib=read_lib(q)
                tokens=nlp(dict(op='nlp',text=s))
                try:rows=targets(x,tokens,lib)
                except ValueError as exc:raise HTTPException(422,str(exc)) from None
                data=compute(x,rows,lib,gpu,lambda key:get(q,key,True))
                for r in data['rows']:
                    if r['origin']=='本地 Qwen':save(q,r['key'],r,True)
                data['seconds']=round(time.monotonic()-start,2)
                data['id']=signature([EDITION,x.model_dump(),data,time.time_ns()])
                save(q,data['id'],data)
                if get(q,data['id'])!=data:raise RuntimeError('写入复核失败')
                c.commit()
                return data
        except HTTPException:raise
        except Exception as exc:
            print('local words failed',type(exc).__name__,flush=True)
            raise HTTPException(503,'本地查词失败，本次未保存。请重试。') from None
