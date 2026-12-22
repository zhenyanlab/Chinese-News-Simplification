"""F 使用 E 的同一组提示、解码参数与测试顺序。"""
import csv,json,time
from tests.process_eval import generate,CASES
from backend.dpo_gpu import F,checksum,folder,sha,INSTRUCTION,ROOT,load,PeftModel
from backend.process_format import parse

def run():
    meta=json.loads((F/'complete.txt').read_text())
    assert meta['parent_sha']==checksum(folder()) and meta['adapter_sha']==checksum(F)
    assert meta['prompt_sha']==sha(INSTRUCTION)
    tok,base=load('4b')
    base.config.use_cache=True
    model=PeftModel.from_pretrained(base,F,local_files_only=True,is_trainable=False)
    assert model.active_adapters
    start=time.monotonic()
    texts,sig,tokens=generate(model,tok)
    assert sig=='7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134'
    rows=[[a[i],s,*parse(s)] for (a,i),s in zip(CASES,texts,strict=True)]
    path=ROOT/'output'/'plain-dpo.csv'
    with path.with_suffix('.tmp').open('w',encoding='utf8',newline='') as f:
        csv.writer(f).writerows(rows)
    with path.with_suffix('.tmp').open(encoding='utf8',newline='') as f:
        assert list(csv.reader(f))==[[str(v) for v in r] for r in rows]
    path.with_suffix('.tmp').replace(path)
    print('DPO',len(rows),tokens,round(time.monotonic()-start,1),sig,flush=True)

if __name__=='__main__':run()
