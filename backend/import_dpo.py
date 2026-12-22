"""将一次冻结的 F 组评测追加到网页报告，原始四行和 PDF 不变。"""
import csv,hashlib,json
from .db import Store
from .reports import schema,signature,read_version,append_dpo
from .primary_lex import read,SHA
from .report_metrics import analyse
from .process_format import ROOT,parse,folder,INSTRUCTION,sha

def export_rows():
    path=ROOT/'output'/'plain-dpo.csv'
    d=ROOT/'weights'/'compare-v1-4b-dpo'
    meta=json.loads((d/'complete.txt').read_text())
    def check(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    if (check(path)!='81bfec8eef2b4a60569c057bdf2ef939e03b0b11992ee969897bed2e8aa3ddbe'
        or meta['data_sha']!='b38856c1e82365d4f273be3e375a40f236cb7ecdeccab8a18d362b85a463246a'
        or meta['adapter_sha']!=check(d/'adapter_model.safetensors')
        or meta['parent_sha']!=check(folder()/'adapter_model.safetensors')
        or meta['prompt_sha']!=sha(INSTRUCTION)):
        raise ValueError('模型或评测导出不匹配')
    with path.open(encoding='utf8',newline='') as f, (path.parent/'plain-v1.csv').open(encoding='utf8',newline='') as e:
        rows=[]
        for (src,raw,body,extra,fmt),parent in zip(csv.reader(f),csv.reader(e),strict=True):
            if src!=parent[0] or parse(raw)!=(body,extra,fmt) or fmt!='仅改写':raise ValueError('评测格式错误')
            rows.append((src,parent[2],raw,body))
    return meta['adapter_sha'],rows

def insert(db,adapter,rows):
    primary={w:(1,) for w,lv in read(db).items() if min(lv)<=3}
    if len(primary)!=11677:raise ValueError('词库不完整')
    with db.connect() as con,con.cursor() as q:
        q.execute('SELECT digest,lex_sha FROM report_source WHERE id=1 FOR UPDATE')
        row=q.fetchone()
        if not row or row[1]!=SHA:raise ValueError('请先导入四行报告和词库')
        base=row[0]
        groups=read_version(q,'latest')
        values=[]
        data=[]
        for g,(src,e,raw,body) in zip(groups,rows,strict=True):
            texts={r['code']:''.join(p[0] for p in r['parts']) for r in g['rows']}
            if (src,e)!=(texts['A'],texts['E']) or parse(raw)!=(body,'','仅改写'):
                raise ValueError('A、E 或 F 正文不匹配')
            parts,m=analyse('F',body,src,primary)
            data.append([raw,dict(code='F',parts=parts,metrics=m)])
            values.append((g['id'],base,adapter,raw,body,json.dumps(parts,ensure_ascii=False),json.dumps(m)))
        digest=signature([base,adapter,data])
        q.execute('SELECT COUNT(*) FROM report_dpo')
        if not q.fetchone()[0]:
            q.executemany('INSERT INTO report_dpo VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',[(*v,digest) for v in values])
        if append_dpo(q,groups,base)!=digest:raise ValueError('F 已入库内容冲突，未覆盖')
        con.commit()
    return digest

if __name__=='__main__':
    db=Store()
    schema(db)
    print('DPO',insert(db,*export_rows()))
