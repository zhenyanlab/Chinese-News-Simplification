"""110 版用真实推理记录在临时 MySQL 和 Chrome 核对，测完销毁测试实例。"""
from pathlib import Path
import tempfile,json
from playwright.sync_api import sync_playwright,expect
from backend.publish_compare import assemble,publish,summary,load,store_snapshot,Store,text
from backend.experiments import catalog
from backend.primary_lex import SHA
from backend.process_format import ROOT
from backend.reports import schema
from tests.report_e2e import serve

def chrome(url,groups):
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        pg=b.new_page(viewport=dict(width=1240,height=1200))
        errors=[]
        pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.set_default_timeout(16000)
        pg.goto(url+'/report?version=110')
        if errors:raise AssertionError(errors)
        expect(pg.locator('article')).to_have_count(100,timeout=15000)
        expect(pg.locator('.rp-A .rp-score')).to_have_count(0)
        expect(pg.locator('.rp-subscore')).to_have_count(1000)
        assert pg.locator('.rp-content').all_text_contents()==[text(r) for g in groups for r in g['rows']]
        table=pg.get_by_role('table',name='同题比较')
        for j,(code,s) in enumerate(summary(groups).items()):
            cells=table.locator('tbody tr').nth(j).locator('td').all_text_contents()
            assert cells==[str(s[k]) for k in ['failed','unchanged','changed_ok']]+[f"{s['hits']} / 149",f"{s['coverage']:.2f}%",f"{s['mean']:.2f}"],(code,cells)
        pg.screenshot(path=str(ROOT/'tmp/pdfs/compare-110.png'))
        pg.get_by_role('button',name='训练方式').click()
        expect(pg.locator('.rp-content')).to_have_count(500)
        pg.get_by_label('展示 C',exact=True).uncheck()
        pg.reload()
        expect(pg.locator('.rp-content')).to_have_count(400,timeout=10000)
        pg.get_by_label('评测范围').select_option('古文')
        expect(pg.locator('article')).to_have_count(18)
        pg.get_by_role('button',name='只看不合格').click()
        expect(pg.locator('article')).to_have_count(len([g for g in groups if g['kind']=='古文' and any(r['code'] in 'EFG' and r['review']['failed'] for r in g['rows'])]))
        pg.get_by_role('button',name='重置').click()
        pg.fill('input[type=search]','C21')
        for code in 'CE':expect(pg.locator('.rp-'+code+' .rp-reason')).to_contain_text('寒假')
        pg.fill('input[type=search]','K49')
        expect(pg.locator('.rp-K .rp-bad')).to_be_visible()
        expect(pg.locator('.rp-K .rp-reason')).to_contain_text('喷灌')
        pg.locator('.rp-J .rp-htrace summary').click()
        expect(pg.locator('.rp-J .rp-htokens')).to_be_visible()
        for w in [320,390,720,1160]:
            pg.set_viewport_size(dict(width=w,height=1100))
            assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
        for version,n in [('108',324),('109',300),('110',1100)]:
            pg.get_by_label('实验版本').select_option(version)
            expect(pg.locator('.rp-content')).to_have_count(n,timeout=12000)
        assert not errors,errors
        b.close()
    print('PASS 1100 rows / 1000 grades, summary, presets, checkboxes, filters, reload, C21 E21 K49, J trace, mobile, 108/109/110')

def test():
    db=Store()
    vs,cfg,groups,sig=assemble(db)
    with db.connect() as c,c.cursor() as q:
        q.execute('SELECT id,source_sha,lex_sha,source_pdf,appendix,digest FROM report_source WHERE id=1')
        record=q.fetchone()
        old={k:load(q,vs[k]) for k in (108,109)}
        q.execute('SELECT edition,term,stages FROM compulsory_lex WHERE edition=%s',(SHA,))
        vocab=q.fetchall()
        q.execute('SHOW CREATE TABLE compulsory_lex')
        ddl=q.fetchone()[1]
    with tempfile.TemporaryDirectory() as path:
        t=Store(test=True)
        t.data=Path(path)/'isolated'
        with t.server():
            schema(t)
            with t.connect() as c,c.cursor() as q:
                q.execute(ddl)
                q.executemany('INSERT INTO compulsory_lex VALUES(%s,%s,%s)',vocab)
                q.execute('INSERT INTO report_source(id,source_sha,lex_sha,source_pdf,appendix,digest) VALUES(%s,%s,%s,%s,%s,%s)',record)
                for v,(conf,gs) in old.items():store_snapshot(q,v,vs[v],conf,[],gs,None)
                c.commit()
            for case in ('missing','order','wrong','score'):
                bad=json.loads(json.dumps(groups))
                if case=='missing':bad[99]['rows'].pop()
                if case=='order':bad.reverse()
                if case=='wrong':bad[48]['rows'][-1]['parts']=[['伪造',False]]
                if case=='score':bad[20]['rows'][2]['review']['total']=100
                try:publish(t,vs,cfg,bad,sig)
                except ValueError:pass
                else:raise AssertionError(case)
            with t.connect() as c,c.cursor() as q:assert len(catalog(q))==2
            key=publish(t,vs,cfg,groups,sig)
            assert publish(t,vs,cfg,groups,sig)==key
        with t.server(),t.connect() as c,c.cursor() as q:
            config,after=load(q,key)
            assert after==groups and config['comparison']['stats']==summary(groups)
            assert catalog(q)[-1]['generation']==1 and all(load(q,vs[v])==old[v] for v in old)
            with serve(t) as url:chrome(url,after)
if __name__=='__main__':test()
