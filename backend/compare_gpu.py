"""统一的四组 4B 推理。子进程只接收上下文和已发布的权重路径，不接收参考答案。"""
import json,sys
from .dpo_gpu import load,checksum,ROOT,PeftModel
from tests import process_eval

def main(job):
    process_eval.CASES=job['inputs']
    tok,base=load('4b')
    base.config.use_cache=True
    for code,meta in job['arms'].items():
        model=base
        if meta:
            path=ROOT/meta['path']
            if checksum(path)!=meta['adapter_sha']:raise ValueError('权重校验失败')
            model=PeftModel.from_pretrained(base,path,local_files_only=True,is_trainable=False)
        raw,sig,tokens=process_eval.generate(model,tok)
        print('RESULT '+json.dumps(dict(code=code,raw=raw,sig=sig,tokens=tokens)),flush=True)
        if meta:
            base=model.unload()
            if any('lora_' in k for k,p in base.named_parameters()):raise ValueError('适配器残留')

if __name__=='__main__':main(json.load(sys.stdin))
