"""本地推理。每个词位独立输入，批内互不可见。"""
import contextlib,json,sys,os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
from .qlora import load,torch

@torch.inference_mode()
def generate(data,model,tok,retry=False):
    model.eval()
    if getattr(model,'peft_config',None):raise ValueError('只允许原始基模')
    answers=[]
    for j in range(0,len(data['items']),8):
        batch=data['items'][j:j+8]
        prompts=[tok.apply_chat_template([
            dict(role='system',content=data['prompt']),
            dict(role='user',content=json.dumps(x,ensure_ascii=False))],
            tokenize=False,add_generation_prompt=True,enable_thinking=False) for x in batch]
        inputs=tok(prompts,padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
        ids=model.generate(**inputs,use_cache=True,do_sample=False,temperature=None,top_k=None,top_p=None,
            max_new_tokens=90,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)[:,inputs.input_ids.shape[1]:]
        for seq,txt in zip(ids.tolist(),tok.batch_decode(ids,skip_special_tokens=True),strict=True):
            if tok.eos_token_id not in seq:raise ValueError('本地候选生成中断')
            try:
                obj=json.loads(txt.strip().removeprefix('```json').removesuffix('```').strip())
                if not isinstance(obj,dict) or not isinstance(obj.get('words'),list) or len(obj['words'])>5 or not obj.get('sense'):
                    raise ValueError('格式不符')
            except ValueError:
                if retry:raise
                print('retry local item',len(answers)+1,file=sys.stderr)
                task=dict(items=[data['items'][len(answers)]],prompt=data['prompt']+'严格使用双引号，最多给两个候选。')
                obj=generate(task,model,tok,True)[0]
            answers.append(obj)
        print('Qwen3.5-4B',len(answers),'/',len(data['items']),file=sys.stderr,flush=True)
    return answers

if __name__=='__main__':
    with contextlib.redirect_stdout(sys.stderr):
        tok,model=load('4b')
        answers=generate(json.load(sys.stdin),model,tok)
    print(json.dumps(answers))
