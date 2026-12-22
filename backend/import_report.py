"""一次性导入。仅此命令读取旧版导出，在线请求不需要 CSV、HTML 或 PDF 路径。"""
import re,hashlib
from .db import Store
from .primary_lex import read as lexicon
from .reports import ingest,schema,signature
def sources():
    from tests.process_report import dataset,read,ARTICLES,NAMES
    from tests.pdf_web import snapshot
    from tests.baseline_pdf import PDF
    latest=dataset()
    pdf,html=snapshot(latest,read)
    raw=PDF.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='e06d9e9989e5a187cbc126a79803c8ac9e0fa68e3bfb56d0eb97c542df057565':
        raise ValueError('PDF 不是 v1.0 存档')
    authors={'卖炭翁':'白居易','静夜思':'李白','蚕妇':'张俞'}
    def arrange(data):
        out=[]
        for title,article in zip(NAMES,ARTICLES,strict=True):
            for j,text in enumerate(article,1):
                row=data[len(out)]
                if text!=row['A']:raise ValueError('题序不一致')
                out.append((title,authors.get(title,''),j,len(article),row))
        return out
    appendix=[]
    for line in html.strip().splitlines():
        parts=re.findall(r'>([^<>]+)<',line)
        if line.startswith('<h1'):kind='title'
        elif line.startswith('<h2'):kind='section'
        elif line.startswith('<p '):kind='text'
        elif 'class="entry"' in line:kind='entry'
        elif 'class="flow"' in line:kind='flow'
        else:raise ValueError(line[:40])
        if not parts:raise ValueError('附录缺少内容')
        appendix.append(dict(kind=kind,parts=parts))
    return dict(pdf=arrange(pdf),latest=arrange(latest)),appendix,raw

def import_data(db):
    schema(db)
    return ingest(db,*sources(),lexicon(db))

if __name__=='__main__':
    def history(db):
        with db.connect() as c,c.cursor() as q:
            q.execute('SELECT id,version,verdict,SHA2(CAST(payload AS CHAR),256) FROM news ORDER BY id')
            rows=q.fetchall()
            return len(rows),signature(rows)
    with Store().server() as db:
        before=history(db)
        print('import',import_data(db))
        assert before==history(db)
        print('news unchanged',before[0])
