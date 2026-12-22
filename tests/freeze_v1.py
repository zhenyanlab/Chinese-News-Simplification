"""一次性生成离线 v1 快照，不写数据库、环境文件或已有版本。"""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
from tests.process_report import ROOT,dataset
from tests.baseline_pdf import PDF
assert len(dataset())==36
archive=ROOT/'output/chinese-simplification-v1.0.zip'
files=[ROOT/n for n in ['README.md','start.ps1','启动中文新闻简化.cmd','requirements.txt','backend/.env.example',
    'frontend/app.jsx','frontend/style.css','frontend/index.html','frontend/package.json','frontend/package-lock.json','frontend/dist/app.js',
    'output/distillation-comparison.html','output/qwen3.5-4b-original.txt','output/bench-teacher.csv','output/process-teacher.csv',
    'output/process-base.csv','output/process-answer.csv']]
files+=[PDF]+list((ROOT/'backend').glob('*.py'))+[f for f in (ROOT/'tests').glob('*.py') if f.name!='reports.py']
files+=[ROOT/'weights/compare-v1-4b-answer'/n for n in ('adapter_model.safetensors','adapter_config.json','complete.txt')]
assert sha256(PDF.read_bytes()).hexdigest()=='e06d9e9989e5a187cbc126a79803c8ac9e0fa68e3bfb56d0eb97c542df057565'
manifest={}
with ZipFile(archive,'x',compression=ZIP_DEFLATED,compresslevel=2) as z:
    for f in files:
        k=f.relative_to(ROOT).as_posix()
        assert k not in manifest and f.is_file() and f.name not in ('.env','.env.test')
        data=f.read_bytes()
        manifest[k]=sha256(data).hexdigest()
        z.writestr(k,data)
    z.writestr('SHA256SUMS.txt',''.join(f'{v}  {k}\n' for k,v in sorted(manifest.items())))
with ZipFile(archive) as z:
    assert z.testzip() is None and all(sha256(z.read(k)).hexdigest()==v for k,v in manifest.items())
print(len(files),archive.name,sha256(archive.read_bytes()).hexdigest())
