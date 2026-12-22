"""NF4 / QLoRA。五轮连续更新，验证标签始终只用于无梯度打分。"""
import sys,json
from .process_format import ROOT,INSTRUCTION,sha,target,prompt
from .qlora import train
from tests.process_inputs import CASES
ADAPTER=ROOT/'weights'/'compare-v2-4b-answer'

def run(data):
    if [x['round'] for x in data]!=[0]*20+sum(([i]*100 for i in range(1,6)),[]):raise ValueError('批次错误')
    train_docs={x['doc'] for x in data[20:]}
    if train_docs & {x['doc'] for x in data[:20]}:raise ValueError('跨篇泄漏')
    if {a[i] for a,i in CASES} & {s for x in data for s in x['lines']}:raise ValueError('测试泄漏')
    rows=[[x['lines'],x['sentence']-1,target(x['answer'])] for x in data]
    meta=dict(mode='answer',answer_sha=sha(data[20:]),valid_sha=sha(data[:20]),prompt_sha=sha(INSTRUCTION),
              rounds=5,batch=100,seed=314,micro=2,steps=125,teacher='deepseek-flash')
    train('4b',ADAPTER,rows[20:],format_prompt=prompt,cycle=True,validation_rows=rows[:20],micro=2,metadata=meta)

if __name__=='__main__':run(json.load(sys.stdin))
