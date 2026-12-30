"""按需服务的本地进程，BERT 和生成器分别懒加载。"""
import contextlib,json,os,sys
from functools import lru_cache
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
                  HF_HUB_DISABLE_PROGRESS_BARS='1',TOKENIZERS_PARALLELISM='false')

@lru_cache(1)
def encoder():
    from transformers import AutoTokenizer,AutoModelForMaskedLM
    from .fetch_nlp import ROOT
    path=ROOT/'google-bert'/'bert-base-chinese'
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    model=AutoModelForMaskedLM.from_pretrained(path,local_files_only=True,use_safetensors=True).to('cuda').eval()
    return tok,model

def bert(jobs):
    import torch
    tok,model=encoder()
    result=[]
    with torch.inference_mode():
        for i in range(0,len(jobs),24):
            spans=[]
            for s,a,b,w in jobs[i:i+24]:
                spans.extend([(s,a,b),(s[:a]+w+s[b:],a,a+len(w))])
            x=tok([t for t,_,_ in spans],padding=True,return_offsets_mapping=True,return_tensors='pt')
            offsets=x.pop('offset_mapping')
            y=model.base_model(**x.to('cuda')).last_hidden_state
            pooled=[]
            for j,(_,a,b) in enumerate(spans):
                keep=(offsets[j,:,1]>a)&(offsets[j,:,0]<b)
                if not keep.any():raise ValueError('分词位置无效')
                pooled.append(y[j,keep.to('cuda')].mean(0))
            v=torch.stack(pooled)
            result.extend(torch.nn.functional.cosine_similarity(v[::2],v[1::2]).tolist())
    return [round(p,5) for p in result]

@lru_cache(1)
def generator():
    from .qlora import load
    return load('4b')

def infer(task):
    if task['op']=='nlp':
        from .nlp_h import annotate
        return annotate([task['text']])[0]
    if task['op']=='bert':return bert(task['jobs'])
    if task['op']!='generate':raise ValueError('未知操作')
    from .i_qwen import generate
    import torch
    tok,model=encoder()
    items=task['items']
    # 仅给模型与语境相配的小学词提示。预测结果不能直接进入替换列表。
    with torch.inference_mode():
        for item in items:
            s,a=item['sentence'],item['start']
            b=a+len(item['old'])
            length=min(2,b-a)
            x=tok(s[:a]+tok.mask_token*length+s[b:],return_tensors='pt').to('cuda')
            logits=model(**x).logits[x.input_ids==tok.mask_token_id].float().log_softmax(-1)
            vocab=task['primary'][str(length)]
            ids=torch.tensor([tok.convert_tokens_to_ids(list(w)) for w in vocab],device='cuda')
            scores=logits.gather(1,ids.T).mean(0)
            item['primary']=[vocab[k] for k in scores.topk(8).indices.tolist() if vocab[k]!=item['old']]
    tok,model=generator()
    answers=generate(dict(items=items,prompt=task['prompt']),model,tok)
    return [dict(**a,primary=x['primary']) for a,x in zip(answers,items,strict=True)]

def serve():
    for line in sys.stdin:
        try:
            with contextlib.redirect_stdout(sys.stderr):
                answer=infer(json.loads(line))
            print(json.dumps(dict(result=answer),allow_nan=False),flush=True)
        except Exception as exc:
            print(json.dumps(dict(error=type(exc).__name__)),flush=True)

if __name__=='__main__':serve()
