"""教师按篇生成并保留自检记录。API 凭据仅由标准输入接收。"""
import sys,time
from concurrent.futures import ThreadPoolExecutor
from .compare_run import inputs,memo,Store
from .core import client,simplify,SYSTEM
def teacher(db,ask=None):
    contexts=inputs(db)[-1]
    articles=[a for a,i in contexts if i==0]
    def run(lines):
        def infer():
            if not ask:raise LookupError('教师缓存缺失')
            invalid=[]
            for attempt in range(3):
                try:
                    def request(stage,data):
                        if stage=='understand' and attempt:
                            data=dict(data,校验反馈='上次格式校验失败。names 每项必须是本行 text 中完整连续出现的字，不可带方括号、不可补全、不可摘自上下句。没有明确专名请返回空数组。')
                        if stage=='understand' and invalid:
                            data['逐行错误']=invalid[:]
                            data['校验反馈']+=' 文言中人名可能仅写名或省略，若只有简称就只提取简称，无字面专名的行必须 names=[]。'
                        ans=ask(stage,data)
                        if stage=='understand':
                            invalid[:]=[dict(id=j,本行原文=s,禁止填写=n) for j,(s,r) in enumerate(zip(lines,ans.get('rows',[])),1) for n in r.get('names',[]) if isinstance(n,str) and n not in s]
                        return ans
                    result=simplify('\n'.join(lines),[],request)
                    result['attempts']=attempt+1
                    return result
                except (ValueError,RuntimeError) as exc:
                    if attempt==2 or '状态码 4' in str(exc):raise
                    time.sleep(2)
        data=memo(db,'full-flash',['deepseek-flash',{k:SYSTEM[k] for k in ['understand','rewrite','meaning','reading']},lines],infer)
        if [r['a'] for r in data['rows']]!=lines:raise ValueError('原句不一致')
        print('Flash',len(lines),data['status'],flush=True)
        return data['rows']
    rows=run(articles[0])
    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(run,articles[1:]):rows+=batch
    if len(rows)!=100:raise ValueError('缺句')
    return rows
if __name__=='__main__':teacher(Store(),client(sys.stdin.readline().strip()))
