import tempfile,unittest,json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from backend.db import Store
from backend.demand import get,lexicon
from backend.app import ROOT
from tests.report_e2e import serve

def scene(db,url):
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        pg=browser.new_page(viewport={'width':950,'height':940})
        pg.goto(url+'/words')
        def lookup(sentence,w):
            pg.get_by_label('原句',exact=True).fill(sentence)
            pg.get_by_label('目标词',exact=True).fill(w)
            with pg.expect_response(lambda r:r.url.endswith('/api/words'),timeout=220000) as res:
                pg.get_by_role('button',name='查同义词').click()
            r=res.value.json()
            print(w,r,flush=True)
            assert res.value.ok
            expect(pg.locator('.wd-stats')).to_contain_text(f"生成模型调用 {r['calls']} 次")
            with db.connect() as c,c.cursor() as q:assert get(q,r['id'])==r
            return r
        a=lookup('学生将前往公园。','前往')
        assert not a['calls'] and a['rows'][0]['origin']=='词典' and a['rows'][0]['choices']
        b=lookup('工人正在修缮老屋。','修缮')
        assert b['calls']==1 and b['rows'][0]['origin']=='本地 Qwen'
        pg.screenshot(path=str(ROOT/'tmp/pdfs/demand.png'),full_page=True)
        pg.reload()
        expect(pg.locator('.wd-stats')).to_contain_text('已保存的结果')
        last=lookup('工人正在修缮老屋。','修缮')
        assert last['calls']==0 and last['rows'][0]['origin']=='缓存'
        assert last['rows'][0]['choices']==b['rows'][0]['choices']
        for width in [320,390,1080]:
            pg.set_viewport_size(dict(width=width,height=940))
            assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth')
        browser.close()
        return last

def main():
    with Store().connect() as c,c.cursor() as q:
        lib=lexicon(q)
        q.execute('SELECT edition,term,stages FROM compulsory_lex')
        data=q.fetchall()
    with tempfile.TemporaryDirectory() as folder:
        db=Store(test=True)
        db.data=Path(folder)/'isolated'
        with db.server():
            with db.connect() as c,c.cursor() as q:
                q.execute('CREATE TABLE compulsory_lex(edition char(64),term varchar(48),stages JSON)')
                q.executemany('INSERT INTO compulsory_lex VALUES(%s,%s,%s)',data)
                c.commit()
                assert lexicon(q)==lib
            with serve(db) as url:last=scene(db,url)
        with db.server(),db.connect() as c,c.cursor() as q:assert get(q,last['id'])==last
    print('PASS real LTP, BERT, Qwen, Chrome -> FastAPI -> isolated MySQL -> refresh + restart')
if __name__=='__main__':main()
