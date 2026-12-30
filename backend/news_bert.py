"""独立的新闻组。中文 BERT 双向掩码预测和词段相似度，不加载生成模型。"""
import json,os,re,sys,math
from .fetch_nlp import ROOT

def predict(jobs):
    if not jobs:return []
    os.environ['HF_HUB_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer,AutoModelForMaskedLM
    device='cuda' if torch.cuda.is_available() else 'cpu'
    path=ROOT/'google-bert'/'bert-base-chinese'
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,use_fast=True)
    model,info=AutoModelForMaskedLM.from_pretrained(path,local_files_only=True,use_safetensors=True,output_loading_info=True)
    if info.get('missing_keys'):raise RuntimeError(str(info['missing_keys']))
    model.to(device).eval()
    print('H news · BERT MLM',device,len(jobs),'spans',file=sys.stderr)
    tokmap=tok.get_vocab()
    def encode(strings):
        x=tok(strings,padding=True,return_offsets_mapping=True,return_tensors='pt')
        offset=x.pop('offset_mapping')
        if x.input_ids.shape[1]>512:raise ValueError('输入过长')
        return x.to(device),offset
    def vectors(items):
        x,offset=encode([v[0] for v in items])
        y=model.base_model(**x).last_hidden_state
        def pool(i,a,b):
            ix=(offset[i,:,1]>a)&(offset[i,:,0]<b)
            if not ix.any():raise ValueError('词段未能对齐')
            return y[i,ix.to(device)].mean(0)
        return torch.stack([pool(i,a,b) for i,(_,a,b) in enumerate(items)])
    results=[]
    with torch.inference_mode():
        for start in range(0,len(jobs),8):
            group=jobs[start:start+8]
            original=[(s,a,b) for s,a,b,_ in group]
            vec=vectors(original)
            scores=[{} for _ in group]
            emitted=[[] for _ in group]
            lengths=sorted({1,2}|{len(w) for *_,choices in group for w in choices})
            for k in lengths:
                # 只遮盖目标词，位置由分词偏移给出。长短候选分别掩码，按字平均对数概率。
                x,offset=encode([s[:a]+tok.mask_token*k+s[b:] for s,a,b in original])
                ix=x.input_ids==tok.mask_token_id
                if not (ix.sum(1)==k).all():raise ValueError('输入含保留的模型掩码')
                hidden=model.base_model(**x).last_hidden_state[ix].view(len(group),k,-1)
                probs=model.cls(hidden).float().log_softmax(dim=-1).cpu()
                # 双字候选先预测首字，再以它为条件预测次字，避免机械拼接两个独立榜单。
                pair_beams=[[] for _ in group]
                if k==2:
                    prefixes=[]
                    for j,(s,a,b) in enumerate(original):
                        for char_id in probs[j,0].topk(12).indices.tolist():
                            char=tok.convert_ids_to_tokens(char_id)
                            if re.fullmatch('[一-鿿]',char):
                                prefixes.append((j,char,s[:a]+char+tok.mask_token+s[b:],probs[j,0,char_id].item()))
                    for p in range(0,len(prefixes),16):
                        current=prefixes[p:p+16]
                        xx,_=encode([v[2] for v in current])
                        masked=model.base_model(**xx).last_hidden_state[xx.input_ids==tok.mask_token_id]
                        pred=model.cls(masked).float().log_softmax(-1).topk(10,dim=-1)
                        for (j,char,_,lp),ids,vals in zip(current,pred.indices.tolist(),pred.values.tolist(),strict=True):
                            for suffix,prob in zip(tok.convert_ids_to_tokens(ids),vals,strict=True):
                                if re.fullmatch('[一-鿿]',suffix):pair_beams[j].append((char+suffix,lp+prob))
                for j,(_,_,_,allowed) in enumerate(group):
                    if k==1:
                        emitted[j].extend(w for w in tok.convert_ids_to_tokens(probs[j,0].topk(16).indices.tolist()) if re.fullmatch('[一-鿿]',w))
                    elif k==2:
                        emitted[j].extend(w for w,_ in sorted(pair_beams[j],key=lambda t:-t[1])[:32])
                    for word in allowed:
                        if len(word)==k and all(c in tokmap for c in word):
                            scores[j][word]=round(math.exp(sum(probs[j,m,tokmap[c]].item() for m,c in enumerate(word))/k),7)
            # 无同义依据的预测不能流入改写。记录少量样例，便于排查。
            offsets=[];batch=[]
            for j,(s,a,b,choices) in enumerate(group):
                for w in choices:
                    offsets.append((j,w))
                    batch.append((s[:a]+w+s[b:],a,a+len(w)))
            out=[dict(candidates={},proposals=[]) for _ in group]
            for i in range(0,len(batch),16):
                part=offsets[i:i+16]
                changes=vectors(batch[i:i+16])
                sims=torch.nn.functional.cosine_similarity(vec[[j for j,_ in part]],changes)
                for (j,w),sim in zip(part,sims.cpu().tolist(),strict=True):
                    out[j]['candidates'][w]=dict(cos=round(sim,5),mlm=scores[j].get(w,0.),predicted=w in emitted[j])
            for j,(s,a,b,choices) in enumerate(group):
                out[j]['proposals']=[w for w in emitted[j] if w not in choices and w!=s[a:b] and len(w)==min(2,b-a)][:3]
            results.extend(out)
    return results

if __name__=='__main__':
    json.dump(predict(json.load(sys.stdin)),sys.stdout,allow_nan=False)
