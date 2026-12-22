"""读取项目 MySQL 中的教师样本，通过标准输入发给独立 GPU 进程。"""
from .distill import pairs,Store,ROOT
from .fetch_qlora import REVS
import subprocess,json,sys
if __name__=='__main__':
    size=sys.argv[1]
    assert size in REVS
    with Store().server() as db:
        data=pairs(db)
    cmd=[str(ROOT/'.qlora/Scripts/python.exe'),'-B','-u','-X','utf8','-m','backend.qlora',size,'--train']
    if '--manual' in sys.argv:
        from .lessons import TRAIN,samples
        refs={(tuple(lines),i):target for lines,i,target in samples(TRAIN)}
        data=[(lines,i,refs[tuple(lines),i]) for lines,i,_ in data]
        cmd.append('--manual')
    sys.exit(subprocess.run(cmd,cwd=ROOT,input=json.dumps(data).encode('utf8')).returncode)
