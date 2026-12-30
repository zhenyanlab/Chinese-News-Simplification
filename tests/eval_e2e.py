"""把正式推理结果在隔离库重放，检查增量、原句顺序、失败回滚和页面。"""
import json,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from backend.publish_eval import execute,render,publish,summary,Store,load,store_snapshot
from backend.experiments import catalog
from backend.reports import schema
from backend.process_format import ROOT
from tests.report_e2e import serve

def chrome(url,groups):
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        pg=browser.new_page(viewport={'width':1150,'height':1350})
        errors=[]
        pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.goto(url+'/report?version=109')
        expect(pg.locator('article')).to_have_count(100)
        expect(pg.locator('.rp-A .rp-score')).to_have_count(0)
        expect(pg.locator('.rp-hit')).to_have_count(200)
        assert pg.locator('.rp-content').all_text_contents()==[''.join(w for w,_ in r['parts']) for g in groups for r in g['rows']]
        selector=pg.get_by_label('评测范围')
        for name,n in [('新增',64),('原有',36),('古文',18),('古诗',36),('新闻',46),('复核',18),('补词',49)]:
            selector.select_option(name)
            expect(pg.locator('article')).to_have_count(n)
        selector.select_option('新增')
        pg.get_by_label('选择篇目').select_option('田间节水')
        expect(pg.locator('article')).to_have_count(2)
        pg.fill('input[type=search]','K49')
        pg.reload()
        row=pg.locator('article .rp-K')
        expect(row.locator('.rp-code')).to_have_text('K49')
        expect(row.locator('.rp-auditnote')).to_contain_text('灌溉方式')
        row.locator('summary').click()
        expect(row.locator('details')).to_contain_text('滴灌')
        for w in [320,390,720,1160]:
            pg.set_viewport_size(dict(width=w,height=1450))
            assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
        pg.screenshot(path=str(ROOT/'tmp/pdfs/expanded-109.png'))
        pg.get_by_role('button',name='重置').click()
        expect(pg.locator('article')).to_have_count(100)
        pg.fill('input[type=search]','A100')
        expect(pg.locator('article .rp-A .rp-code')).to_have_text('A100')
        pg.get_by_label('实验版本').select_option('108')
        expect(pg.locator('.rp-J')).to_have_count(36)
        expect(pg.locator('.rp-K')).to_have_count(0)
        pg.fill('input[type=search]','F20')
        expect(pg.locator('article')).to_have_count(1)
        pg.get_by_label('实验版本').select_option('109')
        expect(pg.locator('.rp-K')).to_have_count(100)
        assert not errors,errors
        browser.close()
    print('PASS 100 groups / 300 rows, mobile, filters, K49, A100, reload, 108 isolation')

def test():
    db=Store()
    digest,items,lib,runs=execute(db)
    with db.connect() as c,c.cursor() as q:
        cfg,old=load(q,digest)
        q.execute('SELECT id,source_sha,lex_sha,source_pdf,appendix,digest FROM report_source WHERE id=1')
        record=q.fetchone()
    with tempfile.TemporaryDirectory() as path:
        t=Store(test=True)
        t.data=Path(path)/'isolated'
        with t.server():
            schema(t)
            with t.connect() as c,c.cursor() as q:
                q.execute('INSERT INTO report_source(id,source_sha,lex_sha,source_pdf,appendix,digest) VALUES(%s,%s,%s,%s,%s,%s)',record)
                store_snapshot(q,108,digest,cfg,[],old,None)
                c.commit()
            for short in [items[:-1],items[::-1]]:
                try:publish(t,digest,short,runs,lib)
                except ValueError:pass
                else:raise AssertionError('错误样本清单被接受')
            with t.connect() as c,c.cursor() as q:assert len(catalog(q))==1
            key=publish(t,digest,items,runs,lib)
            assert publish(t,digest,items,runs,lib)==key
        with t.server(),t.connect() as c,c.cursor() as q:
            assert load(q,digest)==(cfg,old)
            config,groups=load(q,key)
            assert groups==render(items,runs,lib)
            assert config['demand_report']['stats']==summary(groups)
            assert [g['rows'][0] for g in groups[:36]]==[g['rows'][0] for g in old]
            assert catalog(q)[-1]['generation']==1
            with serve(t) as url:chrome(url,groups)
if __name__=='__main__':test()
