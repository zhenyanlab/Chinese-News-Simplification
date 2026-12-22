"""大陆小学毕业词库试验。原提示作基线，分级提示与分级加短语作两组对照。"""
import jieba,re,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
from .word_trial import DOCS,Store,EXTRA,client,words,key,sha,save,retrieve,teach,gpu,parse,tables
from .primary_lex import SHA,read
from .word_audit import audit

def tokens(s):
    # 同一分词器，括号中的词照常计入，避免把普通词加括号就能回避检查。
    return [w for w in jieba.cut(s.replace('[','').replace(']','')) if re.fullmatch('[一-鿿]+',w)]
def levels(s,lib):
    return [(w,min(lib.get(w,[0]))) for w in tokens(s)]
CUES={'尚未':'还没','运营':'运行','届时':'到那时'}
PHRASES={**EXTRA,'施工方':'负责安装的人','恢复运营':'重新开船','改为':'改到','维修尚未完工':'还没修好',
         '表示':'说','暂停开放':'暂时不开放','无需':'不用','启用':'开始用',
         '仅限':'只有……才可以','出示':'拿出给人看','增设':'多设','未能参与':'没能参加','恢复通车':'重新通车','陆续抵达':'先后到达'}
def guide(s,lib,m,context=''):
    if m==0:return ''
    opts={w:CUES.get(w,'换成意思相同的日常说法') for w,l in levels(s,lib) if l==4}
    if m==2:
        for k,v in PHRASES.items():
            if k=='施工方' and '安装' not in s:continue
            if k=='恢复运营' and '轮渡' not in context+s:continue
            if k=='改为' and '时间' not in s:continue
            if k in s:
                opts={w:t for w,t in opts.items() if w not in k}
                opts[k]=v
    if not opts:return ''
    return '以下只是用词建议，不能改变人物范围、数字、时间、条件、否定和可能性。优先忠于原意。只输出当前句正文。'+'；'.join(w+'可说成“'+v+'”' for w,v in opts.items())
def scoped(s,lib,m):
    return guide(s,lib,m,next((''.join(a) for _,a in DOCS if s in a),''))
def tagfor(lib):
    return sha([SHA,DOCS,[[scoped(s,lib,m) for m in range(3)] for t,a in DOCS for s in a],'primary-1'])
def run(db,ask):
    tables(db)
    lib=read(db)
    tag=tagfor(lib)
    if retrieve(db,tag):return tag
    baseline=retrieve(db,key(words(db)))
    if not baseline:raise ValueError('请先完成原提示基线')
    def job(d,m):
        a=DOCS[d][1]
        k=sha([tag,'t',d,[scoped(s,lib,m) for s in a]])
        value=retrieve(db,k)
        if value:return value
        for attempt in range(2):
            try:
                res=teach(ask,a,lib,m,scoped)
                save(db,k,res)
                return res
            except (ValueError,RuntimeError):
                if attempt:raise
    with ThreadPoolExecutor(max_workers=6) as tp:
        gkey=sha([tag,'gpu'])
        raw=retrieve(db,gkey)
        if not raw:future=tp.submit(gpu,lib,scoped)
        jobs={}
        for d,(title,a) in enumerate(DOCS):
            for m in [1,2]:
                h=tuple(scoped(s,lib,m) for s in a)
                if any(h) and (d,h) not in jobs:jobs[d,h]=tp.submit(job,d,m)
        if not raw:
            raw=future.result()
            save(db,gkey,raw)
        for task in as_completed(jobs.values()):task.result()
    rows=[]
    for d,(title,a) in enumerate(DOCS):
        for i,s in enumerate(a):
            j=len(rows)
            prev=baseline[j]
            assert prev['a']==s
            r=dict(title=title,a=s,hints=[scoped(s,lib,m) for m in range(3)],teacher=[],issues=[],student=[])
            for m in range(3):
                h=tuple(scoped(x,lib,m) for x in a)
                if any(h):
                    row=jobs[d,h].result()['rows'][i]
                    r['teacher'].append(row['b'])
                    r['issues'].append(row['issues'])
                else:
                    r['teacher'].append(prev['teacher'][0])
                    r['issues'].append(prev['issues'][0])
                r['student'].append(parse(raw[j*3+m])[0])
            rows.append(r)
    print('review',len(rows),flush=True)
    audit(db,ask,rows,tag)
    save(db,tag,rows)
    return tag
if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    with Store().server() as db:print('complete',run(db,ask))
