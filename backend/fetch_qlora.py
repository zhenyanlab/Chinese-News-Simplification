"""Download immutable public safetensors snapshots. Verify file sizes and SHA-256."""
import hashlib,json,subprocess,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
BASE=Path(__file__).resolve().parent.parent/'weights'
REVS={'4b':('Qwen3.5-4B','851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a'),
      '8b':('Qwen3-8B','b968826d9c46dd6066d109eabc6255188de91218')}

def fetch(target):
    name,rev=REVS[target]
    root=BASE/name
    root.mkdir(exist_ok=True,parents=True)
    cmd=['curl.exe','-q','-fsSL','--retry','3','--connect-timeout','15','--speed-limit','65000','--speed-time','45']
    info=json.loads(subprocess.check_output(cmd+[f'https://huggingface.co/api/models/Qwen/{name}/revision/{rev}?blobs=true']))
    assert info['sha']==rev
    def download(item):
        fn=item['rfilename']
        if '/' in fn or '\\' in fn or not (fn.endswith(('.json','.txt','.jinja','.safetensors')) or fn=='LICENSE'):return
        file=root/fn
        part=root/(fn+'.download')
        if not file.exists():
            url=f'https://huggingface.co/Qwen/{name}/resolve/{rev}/{fn}'
            if fn.endswith('.safetensors') and 'lfs' in item:
                url=f'https://www.modelscope.cn/models/Qwen/{name}/resolve/master/{fn}'
            if not part.exists() or part.stat().st_size!=item['size']:
                subprocess.run(cmd+['-C','-','-o',str(part),url],check=True)
        path=file if file.exists() else part
        if path.stat().st_size!=item['size']:raise ValueError(fn)
        if 'lfs' in item:
            with path.open('rb') as h:
                if hashlib.file_digest(h,'sha256').hexdigest()!=item['lfs']['sha256']:raise ValueError(fn)
        if path==part:part.rename(file)
        print(target,fn,'OK',flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download,sorted(info['siblings'],key=lambda i:-i['size'])))
    print(target,'complete',flush=True)
if __name__=='__main__':
    for target in sys.argv[1:]:fetch(target)
