"""H 组专用的中文 BERT 编码器。标准输入输出只传原文、候选与分数。"""
import json,sys,os
from .fetch_nlp import ROOT

def scores(batch):
    if not batch:return []
    os.environ['HF_HUB_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer,AutoModel
    device='cuda' if torch.cuda.is_available() else 'cpu'
    path=ROOT/'google-bert'/'bert-base-chinese'
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,use_fast=True)
    model=AutoModel.from_pretrained(path,local_files_only=True,use_safetensors=True).to(device).eval()
    result=[]
    with torch.inference_mode():
        for i in range(0,len(batch),32):
            items=batch[i:i+32]
            spans=[]
            for text,start,end,new in items:
                spans.extend([(text,start,end),(text[:start]+new+text[end:],start,start+len(new))])
            x=tok([a for a,_,_ in spans],return_offsets_mapping=True,return_tensors='pt',padding=True)
            offsets=x.pop('offset_mapping')
            if x.input_ids.shape[1]>512:raise ValueError('BERT 句长超限')
            vec=model(**x.to(device)).last_hidden_state
            pooled=[]
            for j,(_,a,b) in enumerate(spans):
                pick=(offsets[j,:,1]>a)&(offsets[j,:,0]<b)
                if not pick.any():raise ValueError('词段未对齐')
                pooled.append(vec[j,pick.to(device)].mean(0))
            states=torch.stack(pooled)
            result+=torch.nn.functional.cosine_similarity(states[::2],states[1::2]).cpu().tolist()
    print('BERT',device,len(result),'candidates',file=sys.stderr)
    return [round(v,5) for v in result]

if __name__=='__main__':
    json.dump(scores(json.load(sys.stdin)),sys.stdout,allow_nan=False)
