"""单卡 NF4 实验。不同基模用相同指令、随机种子、样本顺序和验证集。"""
import json,math,sys,os,time,random,hashlib
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_PROGRESS_BARS='1',TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoTokenizer
from peft import PeftModel,LoraConfig,get_peft_model
ROOT=Path(__file__).resolve().parent.parent
SYSTEM="""把指定的原句用中国小学六年级学生能懂的自然白话说出来。古诗文要译成现代汉语，新闻要用简单的词和短句。结合前后文理解人物和语气，只改写当前句，不补写邻句内容。保留原意、否定、数字、单位，用方括号标出专名。只输出改写结果，不写分析或标题。"""
from .fetch_qlora import REVS
from .lessons import VALID,samples
from transformers import Qwen3_5ForCausalLM,Qwen3ForCausalLM,BitsAndBytesConfig

def prompt(tok,lines,i):
    before=lines[i-1][-150:] if i else '无'
    after=lines[i+1][:150] if i+1<len(lines) else '无'
    chat=[dict(role='system',content=SYSTEM),dict(role='user',content=f'前句：{before}\n后句：{after}\n原句：{lines[i]}')]
    return tok.apply_chat_template(chat,tokenize=False,add_generation_prompt=True,enable_thinking=False)

def load(size):
    import bitsandbytes as bnb
    torch.manual_seed(314)
    path=ROOT/'weights'/REVS[size][0]
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,padding_side='left')
    cfg=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,
                          bnb_4bit_compute_dtype=torch.bfloat16)
    cls=Qwen3_5ForCausalLM if size=='4b' else Qwen3ForCausalLM
    model,info=cls.from_pretrained(path,quantization_config=cfg,dtype=torch.bfloat16,local_files_only=True,
        device_map={'':0},attn_implementation='sdpa',output_loading_info=True,use_kernels=False)
    if info.get('missing_keys') or info.get('mismatched_keys'):
        raise RuntimeError(str(info)[:700])
    n=sum(isinstance(m,bnb.nn.Linear4bit) for m in model.modules())
    if n<80:raise ValueError('too few quantized modules')
    print('NF4',size,n,'allocated_MiB',torch.cuda.memory_allocated()//1048576,
          'EOS',tok.eos_token_id,'prompt_end',repr(prompt(tok,['你好。'],0)[-50:]),flush=True)
    return tok,model

def train(size,folder,rows,*,format_prompt=prompt,fixed_epochs=False,micro=2,metadata=None,
          cycle=False,validation_rows=None):
    if (folder/'complete.txt').exists():raise FileExistsError(folder)
    train_sources={a[i] for a,i,_ in rows}
    valid_rows=list(samples(VALID)) if validation_rows is None else list(validation_rows)
    if not rows or not valid_rows or train_sources & {a[i] for a,i,_ in valid_rows}:
        raise ValueError('训练和验证必须非空且互斥')
    if cycle and (fixed_epochs or len(rows)!=500 or len(valid_rows)!=20):
        raise ValueError('循环方案须为五批各100条，固定验证20条')
    identity=hashlib.sha256(json.dumps(rows,ensure_ascii=False).encode()).hexdigest()
    source_sha=hashlib.sha256(json.dumps([[a,i] for a,i,_ in rows],ensure_ascii=False).encode()).hexdigest()
    print('data',len(rows),len(valid_rows),identity,flush=True)
    tok,base=load(size)
    base.requires_grad_(False)
    base.config.use_cache=False
    targets=['q_proj','k_proj','v_proj','o_proj','down_proj','up_proj']
    if size=='4b':targets+=['in_proj_qkv','out_proj']
    config=LoraConfig(task_type='CAUSAL_LM',r=8,lora_alpha=16,lora_dropout=0.04,target_modules=targets)
    model=get_peft_model(base,config)
    if cycle:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
    model.print_trainable_parameters()
    params=[p for p in model.parameters() if p.requires_grad]
    def encode(row):
        lines,i,y=row
        x=tok.encode(format_prompt(tok,lines,i),add_special_tokens=False)
        y=tok.encode(y,add_special_tokens=False)+[tok.eos_token_id]
        return (x+y,[-100]*len(x)+y)
    lessons=list(map(encode,rows))
    valid=list(map(encode,valid_rows))
    def loss(batch):
        n=max(len(x) for x,y in batch)
        x=torch.tensor([x+[tok.pad_token_id]*(n-len(x)) for x,y in batch],device='cuda')
        mask=torch.tensor([[1]*len(x)+[0]*(n-len(x)) for x,y in batch],device='cuda')
        labels=torch.tensor([y+[-100]*(n-len(y)) for x,y in batch],device='cuda')
        with torch.autocast(device_type='cuda',dtype=torch.bfloat16):
            return model(input_ids=x,attention_mask=mask,labels=labels,use_cache=False).loss
    @torch.no_grad()
    def evaluate():
        model.eval()
        return sum(loss([row]).item() for row in valid)/len(valid)
    initial=evaluate()
    if not math.isfinite(initial):raise ValueError('invalid initial validation')
    print('base validation',initial,flush=True)
    rng=random.Random(314)
    best=math.inf
    opt=torch.optim.AdamW(params,lr=5e-5)
    start=time.monotonic()
    epochs=[]
    for epoch in range(1,6 if cycle else 3):
        current=lessons[(epoch-1)*100:epoch*100] if cycle else lessons
        rng.shuffle(current)
        model.train()
        train_losses=[]
        for i in range(0,len(current),4):
            opt.zero_grad(set_to_none=True)
            batch=current[i:i+4]
            for j in range(0,len(batch),micro):
                mini=batch[j:j+micro]
                l=loss(mini)
                if not torch.isfinite(l):raise ValueError('nonfinite train loss')
                (l*len(mini)/len(batch)).backward()
                train_losses.extend([l.item()]*len(mini))
            torch.nn.utils.clip_grad_norm_(params,1.0,error_if_nonfinite=True)
            opt.step()
            if i%24==0: print(size,'epoch',epoch,'step',1+i//4,'peak MiB',torch.cuda.max_memory_allocated()//1048576,
                              'sec',int(time.monotonic()-start),flush=True)
        score=evaluate()
        if not math.isfinite(score):raise ValueError('invalid loss')
        epochs.append((sum(train_losses)/len(train_losses),score))
        print('epoch',epoch,epochs[-1],flush=True)
        if (fixed_epochs and epoch==2) or (not fixed_epochs and score<best):
            best=score
            chosen=epoch
            model.save_pretrained(folder,safe_serialization=True,save_embedding_layers=False)
        for group in opt.param_groups:group['lr']*=0.85 if cycle else 0.6
    peak=torch.cuda.max_memory_allocated()//1048576
    metrics=dict(model=REVS[size][0],revision=REVS[size][1],train_sha=identity,source_sha=source_sha,train=len(rows),valid=len(valid),
                 initial=initial,epochs=epochs,chosen=chosen,peak_mib=peak,seconds=round(time.monotonic()-start,1))
    if metadata is not None:metrics['experiment']=metadata
    assert (folder/'adapter_model.safetensors').is_file()
    (folder/'complete.txt').write_text(json.dumps(metrics),encoding='utf8')
    print(metrics,flush=True)

if __name__=='__main__':
    size=sys.argv[1]
    folder=ROOT/'weights'/(('manual-nf4-' if '--manual' in sys.argv else 'flash-nf4-')+size)
    if '--train' in sys.argv:
        train(size,folder,json.load(sys.stdin))
    else:
        load(size)
