"""从 MySQL 读取冻结正文，在同一事务中重算分词、指标和指纹。"""
import json
from .db import Store
from .primary_lex import read,SHA
from .report_metrics import analyse
from .reports import append_dpo,read_version,signature,VERSIONS

def verified(q):
    q.execute('SELECT digest,source_sha,lex_sha,appendix,SHA2(source_pdf,256) FROM report_source WHERE id=1 FOR UPDATE')
    row=q.fetchone()
    if not row or row[1]!=row[4] or row[2]!=SHA:raise ValueError('报告来源校验失败')
    header=[row[1],SHA,json.loads(row[3])]
    versions={edition:read_version(q,edition) for edition in VERSIONS}
    if signature([*header,versions])!=row[0]:raise ValueError('报告原始指纹不匹配')
    digest=append_dpo(q,versions['latest'],row[0])
    return header,versions,row[0],digest

def rescore(db):
    primary={w:(1,) for w,lv in read(db).items() if min(lv)<=3}
    if len(primary)!=11677:raise ValueError('词库不完整')
    with db.connect() as con,con.cursor() as q:
        header,versions,base,old=verified(q)
        changed=[]
        extra=[]
        for edition,groups in versions.items():
            for g in groups:
                lines=g['rows']
                original=''.join(s for s,_ in lines[0]['parts'])
                for line in lines:
                    code=line['code']
                    text=''.join(s for s,_ in line['parts'])
                    parts,metrics=analyse(code,text,original,primary)
                    if (parts,metrics)==(line['parts'],line['metrics']):continue
                    if metrics and metrics['difference']!=line['metrics']['difference']:
                        raise ValueError('原文差异度发生变化')
                    line.update(parts=parts,metrics=metrics)
                    changed.append((edition,code,g['id']))
                    if code!='F':
                        q.execute('UPDATE report_line SET parts=%s,metrics=%s WHERE edition=%s AND seq=%s AND code=%s',
                            (json.dumps(parts,ensure_ascii=False),json.dumps(metrics) if metrics else None,edition,g['id'],code))
                if lines[-1]['code']=='F':extra.append(lines.pop())
        if not changed:return base,old,changed
        base=signature([*header,versions])
        q.execute('UPDATE report_source SET digest=%s WHERE id=1',(base,))
        digest=base
        if extra:
            q.execute('SELECT adapter_sha,raw_body FROM report_dpo ORDER BY seq')
            rows=q.fetchall()
            data=[[raw,line] for (_,raw),line in zip(rows,extra,strict=True)]
            digest=signature([base,rows[0][0],data])
            q.executemany('UPDATE report_dpo SET parts=%s,metrics=%s,base_digest=%s,digest=%s WHERE seq=%s',
                [(json.dumps(line['parts'],ensure_ascii=False),json.dumps(line['metrics']),base,digest,seq)
                 for seq,line in enumerate(extra,1)])
        if verified(q)[2:]!=(base,digest):raise ValueError('重算后校验失败')
        con.commit()
        return base,digest,changed

if __name__=='__main__':
    base,digest,changed=rescore(Store())
    print('updated',len(changed),'base',base,'latest',digest)
