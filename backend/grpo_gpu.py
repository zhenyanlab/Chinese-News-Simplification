"""在线 GRPO。按原句标准化奖励，逐 token 裁剪，参照初始 SFT 适配器约束策略。"""
import json,sys,math,time,random
from .dpo_gpu import torch,PeftModel,load,checksum,ROOT,prompt,sha,INSTRUCTION
from tests.process_eval import generate,CASES

GROUP=4
EPS=0.2
KL=0.025
LR=5e-6
SEED=314
def destination(job):
    if job.get('version')==104:return ROOT/'weights'/'grpo-104-semantic'
    if job.get('version')==103:return ROOT/'weights'/'grpo-103-focus'
    return ROOT/'weights'/('grpo-102-align' if job.get('version')==102 else 'grpo-101-pilot')

def advantages(scores):
    r=torch.as_tensor(scores,dtype=torch.float32)
    if r.ndim!=2 or r.size(1)!=GROUP or not torch.isfinite(r).all():raise ValueError('rewards')
    return (r-r.mean(1,keepdim=True))/(r.std(1,keepdim=True,unbiased=False)+1e-4)

def objective(new,old,ref,advantage,mask):
    ratio=(new-old).exp()
    gain=torch.minimum(ratio*advantage,ratio.clamp(1-EPS,1+EPS)*advantage)
    k=ref-new
    penalty=torch.expm1(k)-k
    avg=lambda x:((x*mask).sum(1)/mask.sum(1)).mean()
    return avg(-gain+KL*penalty),avg(penalty.detach()),avg((abs(ratio.detach()-1)>EPS).float())

def emit(tag,**v):
    print('EVENT '+json.dumps(dict(tag=tag,**v)),flush=True)

def run(job):
    DEST=destination(job)
    path=ROOT/job['parent']['path']
    parent=checksum(path)
    assert job['parent']['adapter_sha']==parent and job['parent']['prompt_sha']==sha(INSTRUCTION)
    pairs=job['pairs']
    assert len(pairs)==120 and sha(pairs)==(job['training_sha'] if job.get('version') in (103,104) else job['parent']['data_sha'])
    assert [x['split'] for x in pairs]==['valid']*20+['train']*100
    assert not {x['doc'] for x in pairs[:20]} & {x['doc'] for x in pairs[20:]}
    assert not {a[i] for a,i in CASES} & {s for x in pairs for s in x['lines']}
    tok,base=load('4b')
    if (DEST/'complete.txt').exists():
        meta=json.loads((DEST/'complete.txt').read_text())
        assert meta['parent_sha']==parent and meta['adapter_sha']==checksum(DEST)
        assert meta['data_sha']==sha(pairs)
    else:
        model=PeftModel.from_pretrained(base,path,local_files_only=True,is_trainable=True)
        model.eval()
        model.config.use_cache=False
        params=[p for n,p in model.named_parameters() if p.requires_grad]
        assert params and all('lora_' in n for n,p in model.named_parameters() if p.requires_grad)
        for m in model.modules():
            if isinstance(m,torch.nn.Dropout):m.p=0.
        fixed=[p.detach().clone() for p in params]
        opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
        prompts=[prompt(tok,x['lines'],x['sentence']-1) for x in pairs]
        @torch.no_grad()
        def sample(order,group):
            model.eval()
            rows=[]
            for j in range(0,len(order),8//group):
                ids=order[j:j+8//group]
                enc=tok([prompts[i] for i in ids],padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
                sampling=dict(temperature=1.,top_p=1.,top_k=0) if group>1 else dict(temperature=None,top_p=None,top_k=None)
                seq=model.generate(**enc,**sampling,do_sample=group>1,num_return_sequences=group,
                    use_cache=True,max_new_tokens=112,repetition_penalty=1.,eos_token_id=tok.eos_token_id,
                    pad_token_id=tok.pad_token_id)[:,enc.input_ids.shape[1]:]
                for k,y in enumerate(seq.tolist()):
                    i=ids[k//group]
                    complete=tok.eos_token_id in y
                    if complete:y=y[:y.index(tok.eos_token_id)+1]
                    text=tok.decode(y,skip_special_tokens=True).strip()
                    rows.append(dict(i=i,text=text,complete=complete,ids=y))
            return rows
        def judge(stage,batch,rows):
            emit('sample',stage=stage,batch=batch,rows=rows)
            reply=json.loads(sys.stdin.buffer.readline())
            assert len(reply)==len(rows)
            return reply
        def evalset(stage):
            rows=sample(list(range(20)),1)
            r=judge(stage,-1,rows)
            return dict(mean=sum(r)/20,failed=sum(x<0 for x in r))
        def pack(rows):
            idx=rows[0]['i']
            assert all(x['i']==idx for x in rows)
            prefix=tok.encode(prompts[idx],add_special_tokens=False)
            n=len(prefix)
            length=max(len(x['ids']) for x in rows)
            ids=torch.tensor([prefix+x['ids']+[tok.pad_token_id]*(length-len(x['ids'])) for x in rows],device='cuda')
            mask=torch.tensor([[1]*(n+len(x['ids']))+[0]*(length-len(x['ids'])) for x in rows],device='cuda')
            return ids,mask,n
        def logps(batch):
            ids,mask,n=batch
            with torch.autocast(device_type='cuda',dtype=torch.bfloat16):
                logits=model(input_ids=ids,attention_mask=mask,use_cache=False,logits_to_keep=ids.shape[1]-n+1).logits
            scores=logits[:,:-1,:].float()
            return scores.gather(-1,ids[:,n:,None]).squeeze(-1)-scores.logsumexp(-1)
        @torch.no_grad()
        def snapshot(batches):
            old=[logps(b).detach() for b in batches]
            current=[p.detach().clone() for p in params]
            try:
                for p,v in zip(params,fixed):p.copy_(v)
                ref=[logps(b).detach() for b in batches]
            finally:
                for p,v in zip(params,current):p.copy_(v)
            return old,ref
        start=time.monotonic()
        initial=evalset('before')
        print('validation initial',initial,flush=True)
        rng=random.Random(SEED);torch.manual_seed(SEED)
        order=list(range(20,120));rng.shuffle(order)
        history=[]
        for step,j in enumerate(range(0,100,8)):
            subset=order[j:j+8]
            rows=sample(subset,GROUP)
            rewards=judge('train',step,rows)
            adv=advantages(torch.tensor(rewards).view(-1,GROUP)).flatten().to('cuda')
            batches=[pack(rows[i:i+2]) for i in range(0,len(rows),2)]
            old,ref=snapshot(batches)
            if step==0:assert all(torch.equal(a,b) for a,b in zip(old,ref))
            model.train()
            stats=[]
            # 同一批在线样本做两次策略更新。第二次使用上一策略的固定采样概率。
            for _ in range(2):
                opt.zero_grad(set_to_none=True)
                for k,b in enumerate(batches):
                    ids,mask,n=b
                    loss,kl,clip=objective(logps(b),old[k],ref[k],adv[2*k:2*k+2,None],mask[:,n:])
                    if not torch.isfinite(loss):raise ValueError('loss')
                    (loss/len(batches)).backward()
                    stats.append([loss.item(),kl.item(),clip.item()])
                torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
                opt.step()
            s=torch.tensor(stats).mean(0)
            info=dict(step=step,questions=len(subset),active=int((adv.view(-1,GROUP).abs().sum(1)>0).sum()),
                reward=sum(rewards)/len(rewards),loss=s[0].item(),kl=s[1].item(),clip=s[2].item())
            history.append(info)
            print('progress',j+len(subset),info,round(time.monotonic()-start,1),flush=True)
        final=evalset('after')
        print('validation final',final,flush=True)
        assert parent==checksum(path)
        model.save_pretrained(DEST,safe_serialization=True,save_embedding_layers=False)
        assert checksum(DEST)!=parent
        meta=dict(objective='grpo',model='Qwen3.5-4B',revision=job['parent']['revision'],data_sha=sha(pairs),
            prompt_sha=sha(INSTRUCTION),parent_sha=parent,adapter_sha=checksum(DEST),seed=SEED,lr=LR,group=GROUP,
            batch=8,train=100,valid=20,beta=KL,clip=EPS,updates=26,epochs=1,history=history,
            initial=initial,final=final,seconds=round(time.monotonic()-start,1),peak_mib=torch.cuda.max_memory_allocated()//1048576)
        (DEST/'complete.txt').write_text(json.dumps(meta))
        base=model.unload()
        del model,opt,fixed,params
        torch.cuda.empty_cache()
    base.config.use_cache=True
    trained=PeftModel.from_pretrained(base,DEST,local_files_only=True,is_trainable=False)
    texts,sig,cost=generate(trained,tok)
    assert sig==job['signature'] and len(texts)==36
    emit('test',raw=texts,meta=meta,signature=sig)

if __name__=='__main__':run(json.loads(sys.stdin.buffer.readline()))
