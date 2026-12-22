"""独立进程只加载新适配器，使用原有 36 条封存测试输入。"""
import csv,json,time
from backend.process_format import ROOT,sha,INSTRUCTION,parse,check_adapter
from backend.cycle_gpu import ADAPTER
from tests.process_eval import load,PeftModel,generate,CASES

def run():
    meta=json.loads((ADAPTER/'complete.txt').read_text())
    check_adapter(meta)
    assert meta['valid']==20 and meta['train']==500
    assert len(meta['epochs'])==5 and meta['chosen']==min(range(1,6),key=lambda i:meta['epochs'][i-1][1])
    tok,base=load('4b')
    base.config.use_cache=True
    model=PeftModel.from_pretrained(base,ADAPTER,local_files_only=True,is_trainable=False)
    start=time.monotonic()
    rows,sig,n=generate(model,tok)
    assert sig=='7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134'
    assert len(rows)==36
    print('held-out',len(rows),'tokens',n,'seconds',round(time.monotonic()-start,1),'format',sum(parse(x)[2]=='仅改写' for x in rows))
    with (ROOT/'output/plain-v2.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f).writerows([(a[i],s,*parse(s)) for (a,i),s in zip(CASES,rows,strict=True)])

if __name__=='__main__':run()
