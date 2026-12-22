"""词库对照实验，限定试验词，按字查香港教育局小学学习字词表。"""
import re,ctypes,httpx,json,sys,time,hashlib,html
from .db import Store
from .process_format import sha
URL='https://www.edbchinese.hk/lexlist_ch/'
# 词义提示由项目编写，是否收录由官方查询结果确定。首列用繁体以准确查询。
PAIRS="""施工方|负责安装的人
餘下|剩下
完畢|完成
尚未|还没
恢復|重新
運營|运行
暫停|先停
照常|照旧
受影響|受到影响
預計|估计
屆時|到时
提前|提早
延長|加长
開放|开放
陸續|接连
抵達|到达
僅限|只让
攜帶|带着
出示|拿出
證件|证件
辦理|办
前往|去
無需|不用
乘客|乘客
改為|改成
啟用|开始用
增設|加设
因故|有事
取消|取消
維修|修理
完工|完成
以免|避免
耽誤|耽误
未能|没能
參與|参加
申請|申请
退還|退回
確定|确定
繼續|继续
通知|通知
現場|现场
免費|免费
人員|人员
預約|预约
提供|提供
結束|结束
安裝|安装
需要|需要
可能|可能
人數|人数"""
def simp(s):
    buf=ctypes.create_unicode_buffer(len(s)+1)
    if not ctypes.windll.kernel32.LCMapStringW(0x804,0x02000000,s,-1,buf,len(buf)):raise ValueError('简繁转换失败')
    return buf.value
def tables(db):
    with db.connect() as c,c.cursor() as q:
        q.execute('CREATE TABLE IF NOT EXISTS pilot_lex (initial_char VARCHAR(8) PRIMARY KEY, src VARCHAR(255), entries JSON, fetched TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
        q.execute('CREATE TABLE IF NOT EXISTS pilot_runs (runkey CHAR(64) PRIMARY KEY, payload JSON, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
        c.commit()
def lex(db):
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT initial_char, src, entries FROM pilot_lex')
        return {a:(b,json.loads(r)) for a,b,r in q.fetchall()}
def fetch(db):
    cache=lex(db)
    wanted=set(k[0] for k in PAIRS.splitlines())-set(cache)
    if not wanted:return
    with httpx.Client(timeout=18,follow_redirects=True) as client:
        def page(p):
            for j in range(3):
                try:
                    r=client.get(URL+p)
                    r.raise_for_status()
                    if 'result.jsp?id=' in r.text or 'class="ci"' in r.text:return r.text
                except httpx.HTTPError:pass
                time.sleep(1+j)
            raise ValueError('查表失败 '+p)
        ids={}
        for n in range(2,22):
            t=page(f'charlist.jsp?searchMethod=stk&searchCriteria={n}&sortBy=ks&jpC=lshk')
            ids.update({k:v for v,k in re.findall(r'result\.jsp\?id=(\d+)[^>]*>(.)</a>',t)})
            if wanted<=set(ids):break
        print('lookup',len(wanted),wanted-set(ids),flush=True)
        for i,ch in enumerate(sorted(wanted & set(ids))):
            p='result.jsp?id='+ids[ch]+'&sortBy=ks&jpC=lshk'
            t=page(p)
            entries={}
            for level,block in re.findall(r'<tr\s+class="ks([12])"[^>]*>(.*?)</tr>',t,re.S):
                match=re.search(r'class="ci"[^>]*>(.*?)</td>',block,re.S)
                if match:
                    w=html.unescape(re.sub('<[^>]+>','',match.group(1))).strip()
                    if re.fullmatch('[一-鿿]+',w):entries[w]=int(level)
            if not entries:raise ValueError((ch,p))
            with db.connect() as c,c.cursor() as q:
                q.execute('INSERT INTO pilot_lex(initial_char,src,entries) VALUES(%s,%s,%s)',(ch,URL+p,json.dumps(entries)))
                c.commit()
            if i%10==0:print(i,ch,len(entries),flush=True)
            time.sleep(.25)
def words(db):
    cache=lex(db)
    result={}
    for line in PAIRS.splitlines():
        term,alt=line.split('|')
        if term[0] not in cache:continue
        url,entries=cache[term[0]]
        result[simp(term)]=dict(level=entries.get(term,0),alt=alt,url=url,term=term)
    return result
if __name__=='__main__':
    with Store().server() as db:
        tables(db)
        fetch(db)
        print({w:x['level'] for w,x in words(db).items()})
