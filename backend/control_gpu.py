"""同一 E 权重出发，比较继续 SFT 和 DPO。"""
import json,sys,subprocess
from .process_format import ROOT,sha,parse,INSTRUCTION,folder
from .dpo_gpu import run,load,checksum,PeftModel
from tests.process_eval import generate,CASES

def main(pairs,objective):
    path=ROOT/'weights'/('controlled-4b-'+objective)
    if not (path/'complete.txt').exists():
        run(pairs,destination=path,objective=objective)
    meta=json.loads((path/'complete.txt').read_text())
    assert meta['objective']==objective and meta['data_sha']==sha(pairs)
    assert meta['parent_sha']==checksum(folder()) and meta['adapter_sha']==checksum(path)
    assert meta['prompt_sha']==sha(INSTRUCTION)
    tok,base=load('4b')
    base.config.use_cache=True
    model=PeftModel.from_pretrained(base,path,local_files_only=True,is_trainable=False)
    texts,sig,cost=generate(model,tok)
    assert sig=='7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134'
    assert len(texts)==36
    print('RESULT '+json.dumps(dict(meta=meta,raw=texts,signature=sig)),flush=True)
if __name__=='__main__':main(json.load(sys.stdin),sys.argv[1])
