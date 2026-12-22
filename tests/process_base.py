"""用与 E 相同的输入独立评测 4 位基模，不加载适配器。"""
from .process_eval import generate
from .process_inputs import CASES
from backend.qlora import load
from backend.process_format import ROOT,parse
import csv,time,hashlib

PROMPTS='7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134'
if __name__=='__main__':
    tok,base=load('4b')
    assert not getattr(base,'peft_config',None)
    assert not any('lora_' in n for n,_ in base.named_parameters())
    base.config.use_cache=True
    start=time.monotonic()
    raw,signature,cost=generate(base,tok)
    assert signature==PROMPTS and len(raw)==len(CASES)==36
    print('base',signature,cost,round(time.monotonic()-start,1))
    dest=ROOT/'output/plain-base.csv'
    with dest.open('w',encoding='utf8',newline='') as f:
        csv.writer(f).writerows([(a[i],s,*parse(s)) for (a,i),s in zip(CASES,raw,strict=True)])
    print(hashlib.sha256(dest.read_bytes()).hexdigest())
