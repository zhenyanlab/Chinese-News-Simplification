"""从发布页核验本篇新闻，再生成一份新改写。"""
import hashlib,re,sys,subprocess,uuid
from .core import client,simplify
from .db import Store
from html.parser import HTMLParser
URL='https://ydyl.gansu.gov.cn/gsydyl/gswt/zjrt/202509/t20250902_30222.html'
EXPECTED='17e38dbee4364e1ff5006e92f6defe76797979b9ccc562960b78a6548651ae50'
class Published(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.hidden=False
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','noscript'): self.hidden=True
    def handle_endtag(self,tag):
        if tag in ('style','script','noscript'): self.hidden=False
    def handle_data(self,s):
        if not self.hidden:self.parts.append(s)
def read_source():
    raw=subprocess.run(['curl.exe','-q','-fsS','--max-time','12',URL],capture_output=True,check=True,timeout=15).stdout
    parser=Published()
    parser.feed(raw.decode('utf-8-sig'))
    text=re.sub(r'\s+','',''.join(parser.parts))
    sentences=re.findall(r'[^。]+。',text)
    # 发布页前后可能存在导航栏文字，只有正文通过校验时才显示。
    for i,s in enumerate(sentences):
        if '8月31日' not in s:continue
        chunk=[s[s.index('8月31日'):],*sentences[i+1:i+9]]
        body='\n'.join(''.join(chunk[a:b]) for a,b in [(0,3),(3,5),(5,7),(7,9)])
        if hashlib.sha256(body.encode()).hexdigest()==EXPECTED:
            return body
    raise ValueError('发布页正文校验失败')

def run():
    text=read_source()
    ask=client(sys.stdin.readline().strip())
    print('读取正文完成，开始逐句改写。',flush=True)
    result=simplify(text,[],ask)
    assert len(result['rows'])==9 and ''.join(r['a'] for r in result['rows'])==text.replace('\n','')
    key=uuid.uuid4().hex
    with Store().server() as store:
        item=dict(**result,url=URL,model='deepseek-flash',title='兰州铁路局2025年暑运客流创新高')
        if len(sys.argv)==3:
            key=uuid.UUID(sys.argv[1]).hex
            with store.connect() as conn,conn.cursor() as c:
                import json
                c.execute('SELECT payload,version,verdict FROM news WHERE id=%s FOR UPDATE',(key,))
                old,version,decision=c.fetchone()
                if version!=int(sys.argv[2]) or decision!='pending' or json.loads(old).get('url')!=URL:
                    raise ValueError('已复核或输入不匹配')
                c.execute('UPDATE news SET payload=%s,version=version+1 WHERE id=%s',(json.dumps(item,ensure_ascii=False),key))
                conn.commit()
        else:store.insert(key,item)
        saved=store.get(key)
        assert saved['rows']==result['rows']
        print(key,result['status'],result['rounds'])
        for r in result['rows']:print(r['id'],r['b'],r['issues'])
if __name__=='__main__':run()
