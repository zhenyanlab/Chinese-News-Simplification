"""H 组仅下载公开权重和分词文件，按固定版本和摘要校验。"""
from pathlib import Path
import hashlib,json,subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[1]/'weights'/'nlp'
MODELS={'google-bert/bert-base-chinese':'8f23c25b06e129b6c986331a13d8d025a92cf0ea',
        'LTP/small':'dea87bf0da3c5d054bbd426a78d7fa9efd347799'}
def fetch(repo):
    rev=MODELS[repo]
    base='https://huggingface.co/'
    curl=['curl.exe','-q','-fsSL','--retry','2','--connect-timeout','15','--speed-limit','4000','--speed-time','60']
    meta=json.loads(subprocess.check_output(curl+[base+'api/models/'+repo+'/revision/'+rev+'?blobs=true']))
    if meta['sha']!=rev:raise ValueError('模型版本不符')
    folder=ROOT/repo
    folder.mkdir(exist_ok=True,parents=True)
    for item in sorted(meta['siblings'],key=lambda x:x['size']):
        name=item['rfilename']
        if name not in ('config.json','tokenizer.json','tokenizer_config.json','vocab.txt','model.safetensors','special_tokens_map.json','added_tokens.json'):continue
        target=folder/name
        part=folder/(name+'.download')
        if not target.exists():
            subprocess.run(curl+['-o',str(part),base+repo+'/resolve/'+rev+'/'+name],check=True)
        path=target if target.exists() else part
        if path.stat().st_size!=item['size']:raise ValueError(name)
        if 'lfs' in item:
            with path.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=item['lfs']['sha256']:raise ValueError(name)
        else:
            h=hashlib.sha1(b'blob '+str(item['size']).encode()+b'\0'+path.read_bytes()).hexdigest()
            if h!=item['blobId']:raise ValueError(name)
        if path==part:part.rename(target)
        print(repo,name,'OK',flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(fetch,MODELS))
