"""重新训练输出蒸馏版前，必须指定独立新版本路径。"""
import sys,json
from .qlora import train
from .process_format import ROOT,INSTRUCTION,prompt,sha,target
from tests.process_inputs import CASES
if __name__=='__main__':
    version=sys.argv[1]
    if not version.isalnum():raise ValueError('请指定新版本号')
    rows=json.load(sys.stdin)
    lessons=[[a,i,target(y)] for a,i,y in rows]
    assert lessons and not {a[i] for a,i in CASES}&{s for a,i,y in lessons for s in a}
    meta=dict(mode='answer',answer_sha=sha(rows),prompt_sha=sha(INSTRUCTION),epochs=2,seed=314,micro=1,steps=2*((len(lessons)+3)//4))
    train('4b',ROOT/'weights'/('compare-'+version+'-4b-answer'),lessons,format_prompt=prompt,fixed_epochs=True,micro=1,metadata=meta)
