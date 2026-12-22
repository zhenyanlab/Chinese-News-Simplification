"""在已训练的 E 上直接偏好优化。冻结参考模型用训练前的逐回答对数概率表示。"""
import time,random,json,sys,hashlib,math
from .qlora import torch,PeftModel,load
from .process_format import ROOT,INSTRUCTION,folder,check_adapter,sha,target,prompt
from tests.process_inputs import CASES
F=ROOT/'weights'/'compare-v1-4b-dpo'
BETA=.15
def checksum(d):return hashlib.sha256((d/'adapter_model.safetensors').read_bytes()).hexdigest()
def margin_loss(current,ref):
    z=BETA*((current[0]-current[1])-(ref[0]-ref[1]))
    return torch.nn.functional.softplus(-z),z

def run(pairs, *, destination=F, objective='dpo'):
    if objective not in ('dpo','sft'):raise ValueError('objective')
    F=destination
    if (F/'complete.txt').exists():raise FileExistsError(F)
    if [x['split'] for x in pairs]!=['valid']*20+['train']*100:raise ValueError('split')
    if {s for x in pairs for s in x['lines']} & {a[i] for a,i in CASES}:raise ValueError('test overlap')
    if {x['doc'] for x in pairs[:20]} & {x['doc'] for x in pairs[20:]}:raise ValueError('validation overlap')
    d=folder()
    meta=json.loads((d/'complete.txt').read_text())
    check_adapter(meta)
    parent=checksum(d)
    tok,base=load('4b')
    base.config.use_cache=False
    model=PeftModel.from_pretrained(base,d,local_files_only=True,is_trainable=True)
    params=[p for p in model.parameters() if p.requires_grad]
    assert params and all('lora_' in n for n,p in model.named_parameters() if p.requires_grad)
    for m in model.modules():
        if isinstance(m,torch.nn.Dropout):m.p=0.
    model.eval()
    def encode(x):
        prefix=tok.encode(prompt(tok,x['lines'],x['sentence']-1),add_special_tokens=False)
        answers=[tok.encode(target(x[k]),add_special_tokens=False)+[tok.eos_token_id] for k in ('chosen','rejected')]
        if answers[0]==answers[1]:raise ValueError('duplicate answers')
        length=max(map(len,answers))
        ids=[prefix+y+[tok.pad_token_id]*(length-len(y)) for y in answers]
        mask=[[1]*(len(prefix)+len(y))+[0]*(length-len(y)) for y in answers]
        return torch.tensor(ids,device='cuda'),torch.tensor(mask,device='cuda'),len(prefix)
    data=[encode(x) for x in pairs]
    def logps(i):
        ids,mask,n=data[i]
        with torch.autocast(device_type='cuda',dtype=torch.bfloat16):
            logits=model(input_ids=ids,attention_mask=mask,use_cache=False,logits_to_keep=ids.shape[1]-n+1).logits
        answer=ids[:,n:]
        # 最后一个提示 token 预测答案首 token，EOS 也计入。只在回答及非填充位置求和。
        scores=logits[:,:-1,:].float()
        lp=scores.gather(-1,answer.unsqueeze(-1)).squeeze(-1)-scores.logsumexp(-1)
        return (lp*mask[:,n:]).sum(-1)
    start=time.monotonic()
    with torch.no_grad():
        refs=torch.stack([logps(i) for i in range(120)]).detach()
    if not torch.isfinite(refs).all():raise ValueError('invalid reference')
    @torch.no_grad()
    def evaluate():
        model.eval()
        if objective=='sft':
            return dict(loss=torch.stack([-logps(i)[0]/(data[i][1][0].sum()-data[i][2]) for i in range(20)]).mean().item())
        metrics=torch.stack([torch.stack(margin_loss(logps(i),refs[i])) for i in range(20)])
        return dict(loss=metrics[:,0].mean().item(),wins=(metrics[:,1]>0).sum().item(),ties=(metrics[:,1]==0).sum().item())
    initial=evaluate()
    if objective=='dpo':assert abs(initial['loss']-math.log(2))<1e-4
    print('initial',initial,'ref computed',flush=True)
    opt=torch.optim.AdamW(params,lr=1e-5,weight_decay=0.)
    rng=random.Random(314)
    history=[]
    best=float('inf')
    for epoch in [1,2]:
        model.train()
        order=list(range(20,120))
        rng.shuffle(order)
        losses=[]
        for j in range(0,len(order),4):
            opt.zero_grad(set_to_none=True)
            for i in order[j:j+4]:
                if objective=='sft':
                    loss=-logps(i)[0]/(data[i][1][0].sum()-data[i][2])
                else:loss,z=margin_loss(logps(i),refs[i])
                if not torch.isfinite(loss):raise ValueError('nonfinite preference loss')
                (loss/4).backward()
                losses.append(loss.item())
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
            opt.step()
            if j%24==0:print(epoch,j+4,'pairs',round(time.monotonic()-start,1),'sec',flush=True)
        scores=evaluate()
        if not math.isfinite(scores['loss']):raise ValueError('invalid validation')
        history.append(dict(train=sum(losses)/len(losses),validation=scores))
        print(epoch,history[-1],flush=True)
        if scores['loss']<best:
            best=scores['loss']
            chosen=epoch
            model.save_pretrained(F,safe_serialization=True,save_embedding_layers=False)
    assert parent==checksum(d) and parent!=checksum(F)
    info=dict(objective=objective,model=meta['model'],revision=meta['revision'],parent_sha=parent,adapter_sha=checksum(F),data_sha=sha(pairs),
              prompt_sha=sha(INSTRUCTION),beta=BETA,lr=1e-5,seed=314,batch=4,train=100,valid=20,chosen=chosen,
              initial=initial,epochs=history,peak_mib=torch.cuda.max_memory_allocated()//1048576,seconds=round(time.monotonic()-start,1))
    (F/'complete.txt').write_text(json.dumps(info),encoding='utf8')
    print(info,flush=True)
if __name__=='__main__':run(json.load(sys.stdin))
