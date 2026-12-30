"""单独的本地 8B 判别器。输入仅含上下文和有方向的替换词对。"""
import sys,contextlib,json,os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
INSTRUCTION="""判断词语在给定句子中的意思是否相同。选择 A 表示可以作通俗的同义改写，B 表示意思不同。只判断语义，允许字数、古今用法、书面与口语不同。对象、时间、数量、否定、动作等事实不能改变，相关不等于同义。
例如“清晨出发”中，清晨和早上选A。“她购置家具”中，购置和买选A。“孩童戏于庭”中，孩童和孩子选A。“食用苹果”中，苹果和梨选B。“明天动工”中，明天和今天选B。“他是医生”中，医生和护士选B。
只回答选项字母。"""

def verify(items):
    from .qlora import load,torch
    tok,model=load('8b')
    model.eval()
    letters=[tok.encode(w,add_special_tokens=False) for w in ('A','B')]
    if any(len(x)!=1 for x in letters):raise ValueError('选项分词不符')
    prompts=[]
    for s,a,b,w in items:
        if not 0<=a<b<=len(s):raise ValueError('词位越界')
        src=s[:a]+'【'+s[a:b]+'】'+s[b:]
        for x,y in [(s[a:b],w),(w,s[a:b])]:
            prompts.append(tok.apply_chat_template([dict(role='system',content=INSTRUCTION),
                dict(role='user',content=f'原句：{src}\n词一：{x}\n词二：{y}\nA 同义，B 不同义。答案')],
                add_generation_prompt=True,tokenize=False,enable_thinking=False))
    margins=[]
    with torch.inference_mode():
        for i in range(0,len(prompts),16):
            x=tok(prompts[i:i+16],padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
            scores=model(**x,use_cache=False,logits_to_keep=1).logits[:,-1,:].float()
            diff=scores[:,letters[0][0]]-scores[:,letters[1][0]]
            if not torch.isfinite(diff).all():raise ValueError('无效判别值')
            margins.extend(round(x,4) for x in diff.tolist())
    return [margins[j:j+2] for j in range(0,len(margins),2)]

if __name__=='__main__':
    with contextlib.redirect_stdout(sys.stderr):out=verify(json.load(sys.stdin))
    print(json.dumps(out,allow_nan=False))
