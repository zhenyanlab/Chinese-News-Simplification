"""真实调用 Flash 原有的 B 行流程，按文章提交，导出带核查标记的独立评测稿。"""
from backend.core import client,simplify,ROOT
from tests.fixtures import TEST,ITEMS
from backend.lessons import TRAIN,VALID
import sys,csv
if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    rows=[]
    assert all(a[i] not in TRAIN+VALID for a,i in ITEMS)
    for lines in TEST:
        result=simplify('\n'.join(lines),[],ask)
        assert [r['a'] for r in result['rows']]==lines
        for r in result['rows']:
            rows.append((r['a'],r['b'],' / '.join(r['issues'])))
        print(len(lines),result['status'],result['rounds'],flush=True)
    assert len(rows)==22
    with (ROOT/'output/bench-teacher.csv').open('w',encoding='utf8',newline='') as out:
        csv.writer(out).writerows(rows)
