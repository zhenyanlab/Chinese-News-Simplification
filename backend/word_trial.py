"""三个条件共享相同原文、上下文、模型和解码参数。试验独立于工作台和训练数据。"""
import subprocess,json,sys,re
from concurrent.futures import ThreadPoolExecutor,as_completed
from .word_pilot import Store,words,tables
from .core import ROOT,client,simplify,validate,review,SYSTEM
from .process_format import sha,parse,INSTRUCTION
DOCS=[
 ('充电桩',['小区新增充电桩36个，比原计划少4个。','施工方表示，余下的充电桩可能在月底前安装完毕。']),
 ('轮渡',['因河水上涨，轮渡从8月6日起暂时停航。','何时恢复运营，尚未确定。']),
 ('阅览室',['因屋顶漏水，阅览室明天暂停开放。','图书馆其他区域仍照常开放。']),
 ('报名',['昨天有120人报名，实际到场的比报名的少15人。','未到场的同学可在3天内申请退款。']),
 ('校车',['新校车预计下周一启用。','届时，乘客无需提前预约。']),
 ('体育馆',['体育馆维修期间，仅限工作人员进入。','请出示证件，以免耽误入场。']),
 ('活动',['未能参与本次活动的同学，可前往办公室办理退款。','学校将在5天内退还费用。']),
 ('公交',['首批公交车已陆续抵达车站。','车站将在东门增设2个候车区。']),
 ('道路',['道路维修尚未完工。','原定周五恢复通车的计划已取消。']),
 ('博物馆',['博物馆每周三免费开放。','参观时间从上午9点改为上午10点。'])]
EXTRA={'安装完毕':'装好','余下':'剩下','照常开放':'像平时一样开放','恢复运营':'重新开船（轮渡语境）',
       '提前预约':'提前约好','届时':'到那时','以免耽误':'免得耽误','办理退款':'去退钱','陆续抵达':'一辆接一辆地到了（公交车语境）',
       '尚未完工':'还没修好','恢复通车':'重新让车通行','改为':'改到（时间语境）','未到场':'没来','实际到场':'实际来'}
def hits(s,lib):
    s=re.sub(r'\[[^]]*\]','',s)
    return [w for w,x in lib.items() if x['level']!=1 and w in s]
def hint(s,lib,mode):
    if not mode:return ''
    suggestions={w:lib[w]['alt'] for w in hits(s,lib)}
    if mode==2:
        for k,v in EXTRA.items():
            if k in s:
                suggestions={w:t for w,t in suggestions.items() if w not in k}
                suggestions[k]=v
    if not suggestions:return ''
    return '下面是本句的口语表达建议。符合原意才使用，保留时间、条件、数量、身份、可能性和否定，不添加信息。只输出当前句正文。'+'；'.join(w+'可说成“'+v+'”' for w,v in suggestions.items())
def key(lib):
    return sha([DOCS,lib,EXTRA,INSTRUCTION,[[hint(s,lib,m) for m in range(3)] for _,a in DOCS for s in a],'trial-1'])
def retrieve(db,k):
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT payload FROM pilot_runs WHERE runkey=%s',(k,))
        r=q.fetchone()
        if r:return json.loads(r[0])
def save(db,k,result):
    with db.connect() as c,c.cursor() as q:
        q.execute('INSERT INTO pilot_runs(runkey,payload) VALUES(%s,%s)',(k,json.dumps(result,ensure_ascii=False)))
        c.commit()
def gpu(lib,guide=hint):
    tasks=[[a,i,guide(s,lib,m)] for _,a in DOCS for i,s in enumerate(a) for m in range(3)]
    p=subprocess.run([str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-m','backend.word_gpu'],input=json.dumps(tasks).encode(),
        stdout=subprocess.PIPE,cwd=ROOT,check=True,timeout=420)
    responses=json.loads(p.stdout)
    if len(responses)!=len(tasks):raise ValueError('模型回答缺失')
    return responses
def teach(ask,a,lib,m,guide_for=hint):
    def call(stage,data):
        if stage=='rewrite':
            for r in data['逐句改写']:
                guide=guide_for(r['text'],lib,m)
                if guide:r['用词提示']=guide
        return ask(stage,data)
    return simplify('\n'.join(a),[],call)
def run(db,ask,lib):
    if len(lib)!=50:raise ValueError('词表查询不完整')
    tag=key(lib)
    if retrieve(db,tag):return tag
    def job(idx,m):
        a=DOCS[idx][1]
        k=sha([tag,'teacher',idx,[hint(s,lib,m) for s in a]])
        cached=retrieve(db,k)
        if cached:return cached
        for attempt in range(2):
            try:
                res=teach(ask,a,lib,m)
                save(db,k,res)
                return res
            except (RuntimeError,ValueError):
                if attempt:raise
    with ThreadPoolExecutor(max_workers=6) as tp:
        gkey=sha([tag,'student'])
        raw=retrieve(db,gkey)
        if not raw:future=tp.submit(gpu,lib)
        unique={}
        teachers={}
        for d,(_,a) in enumerate(DOCS):
            for m in range(3):
                h=tuple(hint(s,lib,m) for s in a)
                if (d,h) not in unique:unique[d,h]=tp.submit(job,d,m)
                teachers[d,m]=unique[d,h]
        if not raw:
            raw=future.result()
            save(db,gkey,raw)
        print('student',len(raw),flush=True)
        for i,task in enumerate(as_completed(unique.values()),1):
            task.result()
            if i%5==0:print('teacher',i,len(unique),flush=True)
    rows=[]
    for d,(title,a) in enumerate(DOCS):
        for i,s in enumerate(a):
            t=[teachers[d,m].result()['rows'][i] for m in range(3)]
            j=len(rows)*3
            rows.append(dict(title=title,a=s,hints=[hint(s,lib,m) for m in range(3)],teacher=[r['b'] for r in t],
                    issues=[r['issues'] for r in t],student=[parse(x)[0] for x in raw[j:j+3]]))
    save(db,tag,rows)
    return tag
if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    with Store().server() as db:
        tables(db)
        print('complete',run(db,ask,words(db)))
