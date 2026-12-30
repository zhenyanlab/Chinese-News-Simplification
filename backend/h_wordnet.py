"""H 新闻组词义资源。保留 Chinese Open Wordnet 随附的完整授权声明。"""
import hashlib,subprocess
from pathlib import Path
from collections import defaultdict
from functools import lru_cache

PATH=Path(__file__).resolve().parents[1]/'weights'/'nlp'/'cow'
REV='406bf83b3c507a3d1f26e88252d5d66893fd36bf'
FILES={'LICENSE':'81a3cb1f97e120581d67c71424f2de5dd96325d951f991e8a092147a2a4b2321',
       'wn-data-cmn.tab':'379fd2e41d3e1395f9f27cf23a39c6181849ffb4020c14a07ed2a4d4dd651122'}

def read(name,download=False):
    target=PATH/name
    if not target.exists() and download:
        data=subprocess.check_output(['curl.exe','-q','-fsSL','--retry','2','--max-time','90',
          f'https://raw.githubusercontent.com/omwn/omw-data/{REV}/wns/cow/{name}'])
    else:data=target.read_bytes()
    if hashlib.sha256(data).hexdigest()!=FILES[name]:raise ValueError('词网摘要不符')
    if not target.exists():target.write_bytes(data)
    return data.decode('utf8')

@lru_cache(maxsize=1)
def index():
    read('LICENSE')
    words=defaultdict(set)
    synsets=defaultdict(set)
    for line in read('wn-data-cmn.tab').splitlines():
        if not line or line.startswith('#'):continue
        key,field,word=line.split('\t',2)
        if field!='cmn:lemma':continue
        synsets[key].add(word)
        words[word,key[-1]].add(key)
    return words,synsets

def synonyms(word,pos):
    words,synsets=index()
    senses=words.get((word,{'d':'r','z':'a'}.get(pos,pos)),())
    return sorted({s for key in senses for s in synsets[key] if s!=word})

if __name__=='__main__':
    PATH.mkdir(exist_ok=True,parents=True)
    for name in FILES:read(name,True)
    print('Chinese Open Wordnet',REV,'synsets',len(index()[1]))
