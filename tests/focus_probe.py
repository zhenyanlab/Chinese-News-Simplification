"""独立的指定词替换测试。不改变网页主评测，匹配预先指定的替换，其他同义改写另行复查。"""
import json,sys,re,subprocess
from backend.process_format import ROOT,sha,INSTRUCTION
CASES="""下雪后，邮递员仍要{前往/去}山村送信。
市里计划为三所幼儿园{购置/买}新床。
园内的石桥{均/都}已有百年历史。
旧衣回收点{近日/最近}搬到了菜市场东门。
公园{拟/打算}开放一片新的野餐区。
老师会在考试前{查验/检查}学生证。
游客{无需/不必}为寄放雨伞付钱。
小镇的书店从2家{增至/增加到}6家。
祖母{昨日/昨天}寄来一盒桂花糕。
这两条新船何时{启用/开始使用}？
今年夏天，村里{日均/平均每天}接待60名游客。
孩子们在树下{用餐/吃饭}。
本周只有周日可以{离校/离开学校}。
展览结束后，画家才回到{国外/外国}。
家长可以在大厅{选购/挑选}要买的书。
游客请勿{饮用/喝}池子里的水。
书店今天{下调/降低}了部分书的价格。
今年学校没有{上调/提高}住宿费。
新建的隧道将在年底{竣工/完工}。
{此后/这以后}，村民再也没有见过那只狐狸。"""

def gpu():
    from backend.dpo_gpu import torch,PeftModel,load,checksum,prompt
    paths,examples=json.loads(sys.stdin.buffer.readline())
    tok,base=load('4b')
    base.config.use_cache=True
    prompts=[prompt(tok,[s],0) for s in examples]
    result=[]
    with torch.inference_mode():
        for path,fingerprint in paths:
            assert checksum(ROOT/path)==fingerprint
            model=PeftModel.from_pretrained(base,ROOT/path,local_files_only=True,is_trainable=False)
            model.eval()
            rows=[]
            for i in range(0,len(prompts),4):
                x=tok(prompts[i:i+4],padding=True,add_special_tokens=False,return_tensors='pt').to('cuda')
                ids=model.generate(**x,use_cache=True,max_new_tokens=256,do_sample=False,temperature=None,
                    top_k=None,top_p=None,eos_token_id=tok.eos_token_id,pad_token_id=tok.pad_token_id)[:,x.input_ids.shape[1]:]
                for sequence,t in zip(ids.tolist(),tok.batch_decode(ids,skip_special_tokens=True)):
                    if tok.eos_token_id not in sequence or not t.strip():raise ValueError('生成不完整')
                    rows.append(t.strip())
            result.append(rows)
            base=model.unload()
            assert not any('lora_' in n for n,_ in base.named_parameters())
    print('PROBE '+json.dumps(result))

def check():
    from backend.grpo_run import grpo_source
    from backend.grpo_reward import Store,norm,primary,source
    from backend.publish_grpo import prepare
    from backend.experiments import load,signature
    from backend.replace_reward import replacements
    from tests.process_inputs import CASES as main
    db=Store()
    vs,cfg,focused,_,lib,_=prepare(db,103)
    with db.connect() as c,c.cursor() as q:
        before=load(q,vs[102]['digest'])[0]['models']['grpo']
    after=cfg['models']['grpo']
    assert before['prompt_sha']==after['prompt_sha']==sha(INSTRUCTION)
    paths=[[before['path'],before['adapter_sha']],['weights/grpo-103-focus',after['adapter_sha']]]
    blocked={norm(s) for x in focused+source(db)[3] for s in [*x['lines'],x['chosen']]}|{norm(a[i]) for a,i in main}
    taught={s for x in focused[20:] for s,t in x['targets']}
    examples=[]
    for i,line in enumerate(CASES.splitlines()):
        a,pair,b=re.split('[{}]',line)
        s,t=pair.split('/')
        x=dict(original=a+s+b,chosen=a+t+b,term=s,target=t)
        assert (s in taught)==(i<10) and norm(x['original']) not in blocked and norm(x['chosen']) not in blocked
        assert replacements(x,x['chosen'],dict(ok=True,swaps=[{'from':s,'to':t}]),lib)==[[s,t]]
        examples.append(x)
    assert len({x['original'] for x in examples})==20
    key=signature([examples,paths,INSTRUCTION,'focus-probe-1'])
    with db.connect() as c,c.cursor() as q:
        q.execute("SELECT payload FROM grpo_record WHERE run_id=%s AND stage='probe' AND batch_id=0",(key,))
        cached=q.fetchone()
    if not cached:
        out=subprocess.run([str(ROOT/'.qlora/Scripts/python.exe'),'-X','utf8','-m','tests.focus_probe','--gpu'],
            input=json.dumps([paths,[x['original'] for x in examples]]).encode()+b'\n',stdout=subprocess.PIPE,check=True)
        old,new=json.loads(next(line[6:] for line in out.stdout.splitlines() if line.startswith(b'PROBE ')))
        assert len(old)==len(new)==20 and all(old+new)
        value=dict(paths=paths,examples=examples,old=old,new=new)
        with db.connect() as c,c.cursor() as q:
            q.execute("INSERT INTO grpo_record VALUES(%s,'probe',0,%s)",(key,json.dumps(value,ensure_ascii=False)))
            c.commit()
    with db.connect() as c,c.cursor() as q:
        q.execute("SELECT payload FROM grpo_record WHERE run_id=%s AND stage='probe' AND batch_id=0",(key,))
        value=json.loads(q.fetchone()[0])
    assert value['paths']==paths and value['examples']==examples
    print('key',key)
    for i,(x,a,b) in enumerate(zip(examples,value['old'],value['new'],strict=True)):
        print(i+1,x['original'],a,b)
    for name in ('old','new'):
        matched=[i+1 for i,(x,y) in enumerate(zip(examples,value[name])) if
            replacements(x,y,dict(ok=True,swaps=[{'from':x['term'],'to':x['target']}]),lib)]
        print(name,matched)
if __name__=='__main__':
    gpu() if '--gpu' in sys.argv else check()
