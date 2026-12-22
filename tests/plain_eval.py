"""同一轮推理，保留三组原始回复及展示正文，历史评测文件不覆盖。"""
import csv,json,time
from backend.process_format import ROOT,check_adapter,folder,parse,INSTRUCTION,sha
from tests.process_eval import generate,load,PeftModel,CASES

def run():
    tok,base=load('4b')
    base.config.use_cache=True
    signature=None
    for name,d in [('base',None),('v1',folder()),('v2',ROOT/'weights/compare-v2-4b-answer')]:
        if d:
            check_adapter(json.loads((d/'complete.txt').read_text()))
            model=PeftModel.from_pretrained(base,d,local_files_only=True,is_trainable=False)
            assert model.active_adapters
        else:
            assert not getattr(base,'peft_config',None)
            model=base
        start=time.monotonic()
        texts,sig,cost=generate(model,tok)
        if not signature:signature=sig
        assert sig==signature and len(texts)==len(CASES)==36
        rows=[(a[i],s,*parse(s)) for (a,i),s in zip(CASES,texts,strict=True)]
        print(name,sig,sha(INSTRUCTION),cost,round(time.monotonic()-start,1),sum(x[1]!=x[2] for x in rows),'invalid',sum(x[4]!='仅改写' for x in rows),flush=True)
        dest=ROOT/'output'/f'plain-{name}.csv'
        with dest.open('w',encoding='utf8',newline='') as f:csv.writer(f).writerows(rows)
        if d:
            base=model.unload()
            assert not any('lora_' in k for k,p in base.named_parameters())
if __name__=='__main__':run()
