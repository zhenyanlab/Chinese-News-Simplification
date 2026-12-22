"""本机对照只接收 A，禁止以教师答案填充 C、E。"""
import subprocess,json,threading
from .core import ROOT,validate
from .process_format import folder,parse,sha,INSTRUCTION
LOCK=threading.Lock()
MODEL='Qwen3.5-4B'
ADAPTER=folder('answer').name

def predict(lines):
    python=ROOT/'.qlora/Scripts/python.exe'
    if not python.is_file() or not (ROOT/'weights'/ADAPTER/'adapter_model.safetensors').is_file():
        raise RuntimeError('Qwen3.5-4B 尚未就绪，未保存不完整的对照。')
    with LOCK:
        try:
            cmd=[str(python),'-B','-X','utf8','-m','backend.student']
            proc=subprocess.run(cmd,cwd=ROOT,input=json.dumps(lines).encode(),capture_output=True,
                                check=True,timeout=600)
            return json.loads(proc.stdout.decode('utf-8'))
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            raise RuntimeError('Qwen3.5-4B 推理失败，请检查显存与模型文件。未保存不完整的对照。') from exc

def add_comparison(result,generate=predict):
    rows=result['rows']
    outputs=generate([r['a'] for r in rows])
    if not isinstance(outputs,list) or len(outputs)!=len(rows) or any(
        not isinstance(o,dict) or any(not isinstance(o.get(k),str) or not o[k].strip() for k in ('c','e'))
        for o in outputs):
        raise ValueError('小模型输出不完整，未保存。')
    for row,out in zip(rows,outputs,strict=True):
        for key in ('c','e'):
            row[key+'_raw']=out[key]
            text,_,fmt=parse(out[key])
            if not text:raise ValueError('小模型未返回正文，未保存。')
            row[key]=text
            row[key+'_issues']=validate(row['a'],text.replace('\n',''),result['names'])
            if fmt!='仅改写':row[key+'_issues'].append('输出格式需核对')
    result['student']={'name':MODEL,'adapter':ADAPTER,'review':'rules-only','layout':'abce','quantization':'NF4',
                       'prompt_sha':sha(INSTRUCTION)}
    return result
