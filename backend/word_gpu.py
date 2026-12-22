"""同一 V1 适配器与解码参数，对各处理组逐题生成，未命中词条时复用基线。"""
import sys,contextlib,json
from .process_format import folder,check_adapter,prompt,INSTRUCTION,parse
from .qlora import load,PeftModel,torch

@torch.inference_mode()
def run(data):
    f=folder()
    check_adapter(json.loads((f/'complete.txt').read_text()))
    tok,base=load('4b')
    model=PeftModel.from_pretrained(base,f,local_files_only=True,is_trainable=False).eval()
    model.config.use_cache=True
    prompts={}
    for task in data:
        a,i,h=task
        p=prompt(tok,a,i)
        if h:p=p.replace(INSTRUCTION,INSTRUCTION+'\n'+h,1)
        prompts.setdefault(p,None)
    items=list(prompts)
    for j in range(0,len(items),4):
        xs=items[j:j+4]
        batch=tok(xs,padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
        ids=model.generate(**batch,use_cache=True,do_sample=False,temperature=None,top_k=None,top_p=None,
             max_new_tokens=256,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)[:,batch.input_ids.shape[1]:]
        for key,seq,raw in zip(xs,ids.tolist(),tok.batch_decode(ids,skip_special_tokens=True),strict=True):
            if tok.eos_token_id not in seq or parse(raw)[2]!='仅改写':raise ValueError('未返回正文')
            prompts[key]=raw.strip()
    out=[]
    for a,i,h in data:
        p=prompt(tok,a,i)
        if h:p=p.replace(INSTRUCTION,INSTRUCTION+'\n'+h,1)
        out.append(prompts[p])
    return out
if __name__=='__main__':
    with contextlib.redirect_stdout(sys.stderr):out=run(json.load(sys.stdin))
    print(json.dumps(out))
