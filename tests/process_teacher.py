from tests.process_inputs import EXTRA
from backend.core import ROOT,simplify,client
import sys,csv
if __name__=='__main__':
    ask=client(sys.stdin.readline().strip())
    review=[]
    for article in EXTRA:
        result=simplify('\n'.join(article),[],ask)
        assert article==[r['a'] for r in result['rows']]
        print(result['status'],result['rounds'],flush=True)
        review.extend((r['a'],r['b'],' / '.join(r['issues'])) for r in result['rows'])
    with (ROOT/'output/process-teacher.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f).writerows(review)
