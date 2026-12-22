"""Offline benchmark from immutable test inputs. Never pass teacher outputs to the students."""
from backend.qlora import ROOT,load,prompt,torch,PeftModel,json,sys,time
from backend.lessons import TRAIN,VALID
from tests.fixtures import ITEMS
import csv,hashlib

@torch.inference_mode()
def generate(tok,model):
    model.eval()
    results=[]
    for j in range(0,len(ITEMS),4):
        batch=ITEMS[j:j+4]
        x=tok([prompt(tok,lines,i) for lines,i in batch],padding=True,return_tensors='pt',
              add_special_tokens=False).to('cuda')
        y=model.generate(**x,do_sample=False,temperature=None,top_k=None,top_p=None, max_new_tokens=160,
                        pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id,
                        use_cache=True)[:,x.input_ids.shape[1]:]
        for row,text in zip(y,tok.batch_decode(y,skip_special_tokens=True)):
            if tok.eos_token_id not in row:raise ValueError('incomplete output '+text[:100])
            if not text.strip():raise ValueError('empty output')
            results.append(text.strip())
        print('generated',len(results),flush=True)
    return results

def run(size):
    assert len(ITEMS)==22 and all(a[i] not in TRAIN+VALID for a,i in ITEMS)
    tok,base=load(size)
    base.config.use_cache=True
    origin=[a[i] for a,i in ITEMS]
    outputs=[origin]
    hashes=[]
    for method in ('base','manual','flash'):
        if method=='base':
            model=base
        else:
            folder=ROOT/'weights'/(method+'-nf4-'+size)
            metadata=json.loads((folder/'complete.txt').read_text(encoding='utf8'))
            hashes.append(metadata['source_sha'])
            model=PeftModel.from_pretrained(base,folder,local_files_only=True,is_trainable=False)
            assert model.active_adapters
        start=time.monotonic()
        column=generate(tok,model)
        assert len(column)==len(ITEMS)
        outputs.append(column)
        print(size,method,'seconds',round(time.monotonic()-start,1),flush=True)
        if method!='base':
            base=model.unload()
            assert not any('lora_' in k for k,p in base.named_parameters())
    assert len(set(hashes))==1
    file=ROOT/'output'/('bench-'+size+'.csv')
    with file.open('w',encoding='utf8',newline='') as f:
        csv.writer(f).writerows(zip(*outputs))
    print(file.name,hashlib.sha256(file.read_bytes()).hexdigest())

if __name__=='__main__':run(sys.argv[1])
