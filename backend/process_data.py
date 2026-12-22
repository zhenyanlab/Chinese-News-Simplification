"""将合格的 Flash 答案交给隔离的 QLoRA 训练进程。"""
import json,subprocess,sys
from .distill import Store,pairs
from .process_format import ROOT
if __name__=='__main__':
    with Store().server() as db:
        rows=pairs(db)
    cmd=[str(ROOT/'.qlora/Scripts/python.exe'),'-B','-u','-X','utf8','-m','backend.process_train',sys.argv[1]]
    subprocess.run(cmd,cwd=ROOT,input=json.dumps(rows).encode(),check=True)
