"""只读报告 API。所有版本、词段、评分和原 PDF 均从项目 MySQL 读取。"""
import hashlib,json
from typing import Literal
from fastapi import HTTPException,Response
from .primary_lex import SHA
from .report_metrics import analyse

VERSIONS=('pdf','latest')
CODES='ABCE'
def signature(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def schema(db):
    from .quality import schema as review_schema
    review_schema(db)
    from .experiments import schema as experiment_schema
    experiment_schema(db)
    with db.connect() as con, con.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS report_source (
            id TINYINT PRIMARY KEY, source_sha CHAR(64) NOT NULL, lex_sha CHAR(64) NOT NULL,
            source_pdf MEDIUMBLOB NOT NULL, appendix JSON NOT NULL, digest CHAR(64) NOT NULL,
            created TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB""")
        q.execute("""CREATE TABLE IF NOT EXISTS report_sentence (
            edition VARCHAR(12) NOT NULL, seq SMALLINT NOT NULL, title VARCHAR(80) NOT NULL,
            author VARCHAR(60) NOT NULL, line_no SMALLINT NOT NULL, line_count SMALLINT NOT NULL,
            PRIMARY KEY(edition,seq)) ENGINE=InnoDB""")
        q.execute("""CREATE TABLE IF NOT EXISTS report_line (
            edition VARCHAR(12) NOT NULL, seq SMALLINT NOT NULL, code CHAR(1) NOT NULL,
            body TEXT NOT NULL, parts JSON NOT NULL, metrics JSON,
            PRIMARY KEY(edition,seq,code)) ENGINE=InnoDB""")
        q.execute("""CREATE TABLE IF NOT EXISTS report_dpo (
            seq SMALLINT PRIMARY KEY, base_digest CHAR(64) NOT NULL, adapter_sha CHAR(64) NOT NULL,
            raw_body TEXT NOT NULL, body TEXT NOT NULL, parts JSON NOT NULL, metrics JSON NOT NULL,
            digest CHAR(64) NOT NULL) ENGINE=InnoDB""")
        con.commit()

def append_dpo(q,groups,base):
    q.execute('SELECT seq,base_digest,adapter_sha,raw_body,body,parts,metrics,digest FROM report_dpo ORDER BY seq')
    rows=q.fetchall()
    if not rows:return base
    if len(rows)!=len(groups):raise ValueError('偏好优化报告不完整')
    adapter,digest=rows[0][2],rows[0][-1]
    data=[]
    for g,(seq,parent,model,raw,body,parts,metrics,sig) in zip(groups,rows,strict=True):
        if (seq,parent,model,sig)!=(g['id'],base,adapter,digest):raise ValueError('偏好优化报告来源不一致')
        line=dict(code='F',parts=json.loads(parts),metrics=json.loads(metrics))
        if ''.join(p[0] for p in line['parts'])!=body:raise ValueError('偏好优化正文不一致')
        data.append([raw,line])
        g['rows'].append(line)
    if signature([base,adapter,data])!=digest:raise ValueError('偏好优化报告校验失败')
    return digest

def read_version(q,edition):
    q.execute("""SELECT s.seq,s.title,s.author,s.line_no,s.line_count,l.code,l.body,l.parts,l.metrics
        FROM report_sentence s JOIN report_line l ON s.edition=l.edition AND s.seq=l.seq
        WHERE s.edition=%s ORDER BY s.seq,l.code""",(edition,))
    groups={}
    for seq,title,author,line,count,code,body,parts,metrics in q.fetchall():
        row=groups.setdefault(seq,dict(id=seq,title=title,author=author,line=line,count=count,rows=[]))
        tokens=json.loads(parts)
        if ''.join(p[0] for p in tokens)!=body:raise ValueError('正文校验失败')
        row['rows'].append(dict(code=code,parts=tokens,metrics=json.loads(metrics) if metrics else None))
    if list(groups)!=list(range(1,37)) or any(''.join(l['code'] for l in g['rows'])!=CODES for g in groups.values()):
        raise ValueError('报告缺少句子或版本行')
    return list(groups.values())

def ingest(db,versions,appendix,pdf,lib):
    if set(versions)!=set(VERSIONS) or not pdf.startswith(b'%PDF-') or not appendix:raise ValueError('报告来源不完整')
    primary={w:(1,) for w,lv in lib.items() if min(lv)<=3}
    if len(primary)!=11677:raise ValueError('词库未就绪')
    src=hashlib.sha256(pdf).hexdigest()
    all_groups={}
    group_rows=[]
    lines=[]
    for edition in VERSIONS:
        data=versions[edition]
        if len(data)!=36:raise ValueError('组数不正确')
        groups=[]
        for i,(title,author,pos,total,body) in enumerate(data,1):
            if set(body)!=set(CODES) or any(not s.strip() for s in body.values()):raise ValueError('缺少模型输出')
            if body['A']!=versions['pdf'][i-1][-1]['A']:raise ValueError('原文不一致')
            group_rows.append((edition,i,title,author,pos,total))
            rows=[]
            for code in CODES:
                parts,metrics=analyse(code,body[code],body['A'],primary)
                rows.append(dict(code=code,parts=parts,metrics=metrics))
                lines.append((edition,i,code,body[code],json.dumps(parts,ensure_ascii=False),json.dumps(metrics) if metrics else None))
            groups.append(dict(id=i,title=title,author=author,line=pos,count=total,rows=rows))
        all_groups[edition]=groups
    digest=signature([src,SHA,appendix,all_groups])
    with db.connect() as con,con.cursor() as q:
        q.execute('SELECT digest,source_sha,lex_sha,appendix,SHA2(source_pdf,256) FROM report_source WHERE id=1 FOR UPDATE')
        existing=q.fetchone()
        if existing:
            if existing[:3]!=(digest,src,SHA) or json.loads(existing[3])!=appendix or existing[4]!=src:
                raise ValueError('版本与已入库报告冲突，未覆盖')
        else:
            q.execute('INSERT INTO report_source(id,source_sha,lex_sha,source_pdf,appendix,digest) VALUES(1,%s,%s,%s,%s,%s)',
                (src,SHA,pdf,json.dumps(appendix,ensure_ascii=False),digest))
            q.executemany('INSERT INTO report_sentence VALUES(%s,%s,%s,%s,%s,%s)',group_rows)
            q.executemany('INSERT INTO report_line VALUES(%s,%s,%s,%s,%s,%s)',lines)
        for edition in VERSIONS:
            if read_version(q,edition)!=all_groups[edition]:raise ValueError('写入后核对失败')
        con.commit()
    return digest

def routes(app,db):
    from . import experiments
    experiments.routes(app,db)
    @app.get('/api/report/source.pdf')
    def source():
        with db.connect() as con,con.cursor() as q:
            q.execute('SELECT source_pdf,source_sha FROM report_source WHERE id=1')
            row=q.fetchone()
        if not row:raise HTTPException(404,'原文件尚未导入')
        if hashlib.sha256(row[0]).hexdigest()!=row[1]:raise HTTPException(503,'原文件校验失败')
        return Response(row[0],media_type='application/pdf',headers={'Content-Disposition':'inline; filename="chinese-simplification-v1.0.pdf"'})

    @app.get('/api/report/{edition}')
    def comparison(edition:Literal['pdf','latest'],version:str|None=None):
        choices=[]
        config=None
        with db.connect() as con,con.cursor() as q:
            q.execute('SELECT source_sha,lex_sha,appendix,digest FROM report_source WHERE id=1')
            row=q.fetchone()
            if not row:raise HTTPException(404,'报告尚未导入')
            try:
                snapshot=None
                if edition=='latest':choices,version,snapshot=experiments.select(q,version)
                if snapshot:
                    config,groups,digest=snapshot
                else:
                    groups=read_version(q,edition)
                    digest=append_dpo(q,groups,row[3]) if edition=='latest' else row[3]
                    if edition=='latest':
                        from .quality import attach
                        attach(q,groups,digest)
            except ValueError:raise HTTPException(503,'报告数据不完整，请核对导入记录。') from None
        return dict(edition=edition,version=version,versions=choices,config=config,groups=groups,appendix=json.loads(row[2]),digest=digest,source_sha=row[0],lex_sha=row[1])
