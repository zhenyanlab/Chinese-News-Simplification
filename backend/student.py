"""工作台 GPU 推理。先取得 C 行，再加载 E 组的独立适配器。"""
import contextlib,json,sys
from .qlora import load,PeftModel,torch
from .process_format import folder,prompt,check_adapter

@torch.inference_mode()
def generate(model,tok,lines):
    model.eval()
    result=[]
    for j in range(0,len(lines),4):
        indices=range(j,min(j+4,len(lines)))
        inputs=tok([prompt(tok,lines,i) for i in indices],padding=True,add_special_tokens=False,
                   return_tensors='pt').to('cuda')
        budget=max(256,max(len(lines[i])*2+80 for i in indices))
        ids=model.generate(**inputs,use_cache=True,do_sample=False,temperature=None,top_k=None,top_p=None,
            max_new_tokens=budget,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)[:,inputs.input_ids.shape[1]:]
        for seq,txt in zip(ids.tolist(),tok.batch_decode(ids,skip_special_tokens=True),strict=True):
            if tok.eos_token_id not in seq or not txt.strip():raise ValueError('incomplete response')
            result.append(txt.strip())
    return result

def run(lines):
    if not isinstance(lines,list) or not lines or not all(isinstance(s,str) and s.strip() for s in lines):
        raise ValueError('invalid input')
    d=folder('answer')
    meta=json.loads((d/'complete.txt').read_text(encoding='utf8'))
    check_adapter(meta)
    tok,base=load('4b')
    base.config.use_cache=True
    assert not getattr(base,'peft_config',None) and not any('lora_' in n for n,_ in base.named_parameters())
    c=generate(base,tok,lines)
    tuned=PeftModel.from_pretrained(base,d,local_files_only=True,is_trainable=False)
    assert tuned.active_adapters
    e=generate(tuned,tok,lines)
    return [dict(c=x,e=y) for x,y in zip(c,e,strict=True)]

if __name__=='__main__':
    with contextlib.redirect_stdout(sys.stderr):
        result=run(json.load(sys.stdin))
    print(json.dumps(result,ensure_ascii=False))
