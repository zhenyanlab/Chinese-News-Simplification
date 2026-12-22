"""对照组仅作评测，不写入工作库。"""
from backend.core import ROOT,client
from backend.app import create
from backend.db import Store
from backend.export import write_report
from backend.lessons import TRAIN,VALID
from fastapi.testclient import TestClient
from pathlib import Path
import tempfile,sys,uuid

from tests.fixtures import POEM

if __name__=='__main__':
    assert all(line not in TRAIN+VALID for line in POEM.splitlines())
    db=Store(test=True)
    ask=client(sys.stdin.readline().strip())
    with tempfile.TemporaryDirectory(dir=ROOT/'backend') as d:
        db.data=Path(d)/'mysql'
        with db.server(),TestClient(create(db,ask)) as c:
            key=uuid.uuid4().hex
            resp=c.post('/api/news',json={'id':key,'text':POEM,'compare':True})
            if resp.status_code!=200:raise RuntimeError(resp.json()['detail'])
            item=db.get(key)
            assert item==resp.json() and [r['a'] for r in item['rows']]==POEM.splitlines()
            for r in item['rows']:print(r['id'],r['b'],r['c'],r['e'],r['issues'],r['c_issues'])
            print(item['status'],item['rounds'])
            write_report(dict(item,title='卖炭翁 · 白居易'),'maitanweng-abce',audit=True)
