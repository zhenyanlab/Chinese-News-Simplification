"""大陆义务教育词表导入。保留跨级信息，导出小学一至六年级词形。"""
import csv,hashlib,httpx,io,json,re
from collections import defaultdict,Counter
from .core import ROOT
from .db import Store
REV='712fb0f0c420f6ceca0778ca46eb3cc3cbc5a9d8'
URL=f'https://raw.githubusercontent.com/zispace/hanzi-words-cycb/{REV}/义务教育常用词表（草案）.tsv'
SHA='66405dc49d0321fdf1d6fe0da36f17a66975b92bcaa39d6a3e64b5cc8ad754df'
OUT=ROOT/'output'
def decode(content):
    if hashlib.sha256(content).hexdigest()!=SHA:raise ValueError('源文件指纹变化')
    reader=csv.reader(io.StringIO(content.decode('utf-8-sig')),delimiter='\t')
    if next(reader)!=['词语','拼音','词性','分级','义类编码']:raise ValueError('格式变更')
    words=defaultdict(set)
    for word,pron,pos,level,code in reader:
        if not re.fullmatch('[一-鿿]+',word) or level not in ('1','2','3','4'):raise ValueError(word)
        words[word].add(int(level))
    return {k:sorted(v) for k,v in words.items()}
def check(lib):
    if Counter(min(ls) for ls in lib.values())!={1:1636,2:4766,3:5275,4:3326}:raise ValueError('分级计数错误')
    if sum(1 for v in lib.values() if min(v)<=3<max(v))!=111:raise ValueError('跨级信息缺失')
def read(db):
    with db.connect() as c,c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS compulsory_lex (edition CHAR(64), term VARCHAR(48) COLLATE utf8mb4_bin,
                 stages JSON NOT NULL, PRIMARY KEY(edition,term)) DEFAULT CHARSET=utf8mb4""")
        q.execute('SELECT term, stages FROM compulsory_lex WHERE edition=%s ORDER BY term',(SHA,))
        lib={k:json.loads(v) for k,v in q.fetchall()}
        if not lib:
            r=httpx.get(URL,timeout=30)
            r.raise_for_status()
            lib=decode(r.content)
            check(lib)
            q.executemany('INSERT INTO compulsory_lex VALUES(%s,%s,%s)',[(SHA,k,json.dumps(v)) for k,v in lib.items()])
            q.execute('SELECT term,stages FROM compulsory_lex WHERE edition=%s ORDER BY term',(SHA,))
            if lib!={k:json.loads(v) for k,v in q.fetchall()}:raise ValueError('入库不一致')
            c.commit()
    check(lib)
    return lib
def export(lib):
    check(lib)
    primary=sorted((k for k,v in lib.items() if min(v)<=3),key=lambda k:(min(lib[k]),k))
    txt=OUT/'primary-1-6.txt'
    table=OUT/'primary-1-6.tsv'
    txt.write_text('\n'.join(primary)+'\n',encoding='utf8')
    with table.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter='\t')
        w.writerow(['词语','最早级别','最早学段','电子版所列全部级别','另有初中级别义项或用法'])
        for term in primary:
            lv=lib[term]
            w.writerow([term,min(lv),['','小学一至二年级','小学三至四年级','小学五至六年级'][min(lv)],'、'.join(map(str,lv)),'是' if 4 in lv else '否'])
    with table.open(encoding='utf-8-sig') as f:
        assert [r[0] for r in list(csv.reader(f,delimiter='\t'))[1:]]==primary==txt.read_text(encoding='utf8').splitlines()
    print(len(primary),len(set(primary)))
if __name__=='__main__':
    with Store().server() as db:export(read(db))
