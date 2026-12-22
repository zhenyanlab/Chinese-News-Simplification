"""独立生成输出蒸馏版改写。测评输入不包含教师答案、教师标签。"""
import csv,json,time
from backend.process_format import ROOT,prompt,folder,parse,sha,INSTRUCTION,check_adapter
from backend.qlora import load,PeftModel,torch
from backend.lessons import TRAIN,VALID
from tests.process_inputs import CASES
from pathlib import Path

@torch.inference_mode()
def generate(model,tok):
    model.eval()
    result=[]
    tokens=0
    prompts=[prompt(tok,a,i) for a,i in CASES]
    for j in range(0,len(prompts),4):
        x=tok(prompts[j:j+4],padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
        ids=model.generate(**x,use_cache=True,max_new_tokens=256,do_sample=False,temperature=None,
                           top_k=None,top_p=None,eos_token_id=tok.eos_token_id,
                           pad_token_id=tok.pad_token_id)[:,x.input_ids.shape[1]:]
        for sequence,text in zip(ids.tolist(),tok.batch_decode(ids,skip_special_tokens=True)):
            if tok.eos_token_id not in sequence or not text.strip():
                raise ValueError(f'incomplete row {len(result)+1}')
            tokens+=sequence.index(tok.eos_token_id)+1
            result.append(text.strip())
        print('decoded',len(result),flush=True)
    return result,sha(prompts),tokens

def run():
    assert all(a[i] not in TRAIN+VALID for a,i in CASES)
    tok,base=load('4b')
    base.config.use_cache=True
    checks=[]
    for mode in ('answer',):
        d=folder(mode)
        meta=json.loads((d/'complete.txt').read_text())
        exp=meta['experiment']
        check_adapter(meta)
        assert exp['mode']==mode and meta['chosen']==2
        model=PeftModel.from_pretrained(base,d,local_files_only=True,is_trainable=False)
        assert model.active_adapters
        start=time.monotonic()
        texts,signature,cost=generate(model,tok)
        checks.append((exp['answer_sha'],meta['source_sha'],signature))
        assert signature=='7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134'
        print(mode,len(texts),cost,round(time.monotonic()-start,1),checks[-1],flush=True)
        with (ROOT/'output'/'plain-v1.csv').open('w',encoding='utf8',newline='') as f:
            csv.writer(f).writerows([(a[i],s,*parse(s)) for (a,i),s in zip(CASES,texts,strict=True)])
        base=model.unload()
        assert not any('lora_' in k for k,p in base.named_parameters())
if __name__=='__main__':run()
