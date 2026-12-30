"""隔离 MySQL 导入、HTTP 接口、Chrome 操作及重启验收。"""
import hashlib,json,tempfile,socket,time,threading
from contextlib import contextmanager
from pathlib import Path
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright,expect
from backend.app import create,Store,ROOT
from backend.reports import schema,ingest,read_version
from backend.import_report import sources,import_data
from backend.primary_lex import read
from backend.rescore import rescore,verified
from backend.quality import jobs,publish,fetch
from backend.report_metrics import tokenizer
from unittest.mock import patch
from backend.import_dpo import insert,export_rows
from tests.process_report import scores
from tests.sentence_diff import measure

def unused(*args):
    raise AssertionError('查看报告不应调用模型')

@contextmanager
def serve(db):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(create(db,unused,unused),log_level='error'))
        t=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        t.start()
        try:
            for _ in range(150):
                if server.started:break
                time.sleep(.05)
            assert server.started
            yield url
        finally:
            server.should_exit=True
            t.join(8)
def install(db):
    schema(db)
    with TestClient(create(db,unused)) as c:
        assert c.get('/api/report/pdf').status_code==404
        assert c.get('/api/report/source.pdf').status_code==404
    versions,app,pdf=sources()
    lib=read(db)
    def reject(version):
        try:ingest(db,version,app,pdf,lib)
        except ValueError:return
        raise AssertionError('应拒绝导入')
    reject(dict(versions,latest=versions['latest'][:-1]))
    with db.connect() as con,con.cursor() as q:
        q.execute('SELECT COUNT(*) FROM report_line')
        assert q.fetchone()==(0,)
    sig=ingest(db,versions,app,pdf,lib)
    assert sig==import_data(db)
    changed=versions['latest'][0][4]
    old=changed['C']
    changed['C']='新内容。'
    reject(versions)
    changed['C']=old
    print('PASS incomplete, empty, repeat import and version conflict',sig)
    adapter,rows=export_rows()
    def invalid(items):
        try:insert(db,adapter,items)
        except ValueError:return
        raise AssertionError('应拒绝 F 导入')
    invalid(rows[:-1])
    invalid(rows[::-1])
    with db.connect() as con,con.cursor() as q:
        q.execute('SELECT COUNT(*) FROM report_dpo')
        assert q.fetchone()==(0,)
    dpo=insert(db,adapter,rows)
    assert dpo==insert(db,adapter,rows) and sig==import_data(db)
    invalid([(*rows[0][:2],'不同。','不同。'),*rows[1:]])
    print('PASS F missing, reversed, repeat and conflict checks',dpo)
    return sig,versions,app,pdf,lib,dpo,rows

def migrate(db):
    # 以旧分词重建生产快照，再验证升级、事务回滚、重复执行和原导入命令。
    def previous(text):
        import re
        return (s for s in tokenizer().tokenize(text,HMM=False) if re.fullmatch('[一-鿿]+',s[0]))
    with patch('backend.report_metrics.word_spans',previous):
        sig,versions,app,pdf,lib,old,rows=install(db)
    assert old=='524dcdc539ca2e6fb5f4a91774de2b19f5dd9d8a7f986f699403a9d58a3860a0'
    def snapshot():
        with db.connect() as con,con.cursor() as q:
            _,versions,_,digest=verified(q)
            texts=[(''.join(w for w,_ in line['parts']),line['code']) for groups in versions.values() for g in groups for line in g['rows']]
            return digest,texts,versions['latest'][12]['rows'][-1]['metrics']
    initial=snapshot()
    assert initial[2]['coverage']==80
    calls=0
    def fail_after_write(q):
        nonlocal calls
        calls+=1
        if calls==2:raise ValueError('模拟写后校验失败')
        return verified(q)
    with patch('backend.rescore.verified',fail_after_write):
        try:rescore(db)
        except ValueError as e:assert str(e)=='模拟写后校验失败'
        else:raise AssertionError('未触发校验失败')
    assert snapshot()==initial
    sig,dpo,changes=rescore(db)
    assert len([x for x in changes if x[0]=='latest'])>=34
    assert rescore(db)==(sig,dpo,[])
    assert sig==import_data(db) and dpo==insert(db,*export_rows())
    updated=snapshot()
    assert updated[1]==initial[1] and updated[2]['coverage']==100 and updated[2]['total']==11
    with db.connect() as con,con.cursor() as q:
        groups=verified(q)[1]['latest']
    # 隔离测试使用固定复核，不依赖远端生产记录或真实模型。
    reviews={k:dict(faith=4,natural=4,brief=4,why='') for k,_ in jobs(groups)}
    reviews['28F'].update(faith=1,why='原句未说明是上课。')
    try:publish(db,'live','0'*64,groups,reviews)
    except ValueError:pass
    else:raise AssertionError('旧报告不应写入')
    result=publish(db,'live',dpo,groups,reviews)
    assert result==publish(db,'live',dpo,groups,reviews)
    assert result['28F']['failed'] and result['28F']['total'] is None
    assert result['13F']['total']==100
    print('PASS rescore rollback, unchanged texts, repeat and reimport',sig,dpo)
    return sig,versions,app,pdf,lib,dpo,rows

def verify_api(db,expected):
    sig,versions,appendix,pdf,lib,dpo,extra=expected
    with TestClient(create(db,unused)) as cli:
        assert cli.get('/api/report/invalid').status_code==422
        assert cli.get('/api/report/source.pdf').content==pdf
        for edition,items in versions.items():
            r=cli.get('/api/report/'+edition)
            assert r.status_code==200
            obj=r.json()
            assert obj['digest']==(sig if edition=='pdf' else dpo) and obj['appendix']==appendix and len(obj['groups'])==36
            assert obj['source_sha']==hashlib.sha256(pdf).hexdigest()
            with db.connect() as c,c.cursor() as q:
                assert [dict(g,rows=[{k:v for k,v in row.items() if k!='review'} for row in g['rows'][:4]]) for g in obj['groups']]==read_version(q,edition)
                if edition=='latest':
                    saved=fetch(q,'live',dpo)
                    assert saved=={str(g['id'])+row['code']:row['review'] for g in obj['groups'] for row in g['rows'][1:]}
                    assert not any('review' in g['rows'][0] for g in obj['groups'])
                q.execute('SELECT raw_body,body FROM report_dpo ORDER BY seq')
                assert list(q.fetchall())==[r[2:] for r in extra]
            for seq,(g,item) in enumerate(zip(obj['groups'],items,strict=True),1):
                assert g['id']==seq and (g['title'],g['author'],g['line'],g['count'])==item[:4]
                bodies=dict(item[4])
                if edition=='latest':bodies['F']=extra[seq-1][-1]
                for letter,line in zip(bodies,g['rows'],strict=True):
                    body=bodies[letter]
                    assert letter==line['code'] and ''.join(p[0] for p in line['parts'])==body
                    m=measure(body,lib)
                    assert [w for w,flag in line['parts'] if flag]==[w for w,l in m['terms'] if l not in (1,2,3)]
                    assert (line['metrics'] is None)==(letter=='A')
        with db.connect() as con,con.cursor() as q:
            q.execute("UPDATE report_dpo SET raw_body='异常' WHERE seq=1")
            con.commit()
            try:
                assert cli.get('/api/report/latest').status_code==503
                assert cli.get('/api/report/pdf').status_code==200
            finally:
                q.execute('UPDATE report_dpo SET raw_body=%s WHERE seq=1',(extra[0][2],))
                con.commit()
    print('PASS API / MySQL, 324 texts, word marks, PDF and appendix')

def chrome(url,versions,via_link=True):
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        ctx=b.new_context(viewport={'width':1080,'height':940})
        pg=ctx.new_page()
        if via_link:
            pg.goto(url)
            with ctx.expect_page() as new:pg.get_by_text('逐句测试报告 ↗').click()
            pg=new.value
        else:pg.goto(url+'/report')
        errors=[]
        pg.on('pageerror',lambda e:errors.append(str(e)))
        for suffix in ('','?edition=pdf','?edition=latest'):
            pg.goto(url+'/report?version=original'+suffix.replace('?','&'))
            allrows=[dict(t[-1],F=row[-1]) for t,row in zip(versions['latest'],export_rows()[1],strict=True)]
            expected=[g[k] for g in allrows for k in 'ABCEF']
            ratings=[]
            for v,w in zip(scores(allrows),scores([dict(x,E=x['F']) for x in allrows]),strict=True):
                ratings.extend([v['B'],v['C'],v['E'],w['E']])
            expect(pg.locator('.rp-content')).to_have_count(180)
            expect(pg.locator('output')).to_have_text('36 组 · 每组 5 行')
            assert pg.url==url+'/report?version=original'
            assert not pg.locator('[aria-label="报告版本"]').count()
            assert 'PDF 原版' not in pg.locator('.rp-head').inner_text()
            assert pg.locator('.rp-content').all_text_contents()==expected
            assert pg.locator('.rp-code').all_text_contents()==[k+str(i) for i in range(1,37) for k in 'ABCEF']
            assert pg.locator('.rp-score').all_text_contents()==[s[0] for s in ratings]
            assert pg.locator('.rp-metric:visible').all_text_contents()==[s[1] for s in ratings]
            assert not pg.locator('.rp-A .rp-score,.rp-A .rp-metric').count()
            assert pg.locator('article mark').evaluate_all("""els=>els.length>0&&els.every(e=>getComputedStyle(e).backgroundColor==='rgb(255, 227, 103)')""")
            for width in (320,390,720,1080):
                pg.set_viewport_size(dict(width=width,height=940))
                assert pg.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth && [...document.querySelectorAll('.rp-line')].every(r=>{let c=r.querySelector('.rp-content'),m=r.querySelector('.rp-metric');return c.getBoundingClientRect().top>=r.querySelector('.rp-label').getBoundingClientRect().bottom-1&&(!m||m.getBoundingClientRect().top>=c.getBoundingClientRect().bottom-1)})""")
        pg.screenshot(path=str(ROOT/'tmp/pdfs/react-report.png'))
        pg.select_option('[aria-label="选择篇目"]','卖炭翁')
        expect(pg.locator('article')).to_have_count(12)
        pg.fill('input[type=search]','F1')
        expect(pg.locator('article')).to_have_count(1)
        pg.reload()
        expect(pg.locator('article')).to_have_count(1)
        expect(pg.locator('.rp-C .rp-content')).to_have_text(versions['latest'][0][-1]['C'])
        expect(pg.locator('.rp-F .rp-content')).to_have_text(allrows[0]['F'])
        expect(pg.locator('.rp-F .rp-label')).to_contain_text('SFT + DPO')
        assert 'edition=' not in pg.url and 'q=F1' in pg.url
        pg.locator('article').screenshot(path=str(ROOT/'tmp/pdfs/report-f1.png'))
        pg.goto(url+'/report?version=original&edition=pdf&q=E1')
        expect(pg.locator('article')).to_have_count(1)
        assert pg.url==url+'/report?version=original&q=E1'
        expect(pg.locator('.rp-C .rp-content')).to_have_text(versions['latest'][0][-1]['C'])
        pg.get_by_role('button',name='重置').click()
        pg.select_option('[aria-label="选择篇目"]','静夜思')
        pg.fill('input[type=search]','F13')
        for refresh in (False,True):
            if refresh:pg.reload()
            expect(pg.locator('article')).to_have_count(1)
            expect(pg.locator('.rp-F .rp-content')).to_have_text('床前，有一片很亮的月光照下来。')
            for code,count in [('E',8),('F',11)]:
                line=pg.locator('.rp-'+code)
                expect(line.locator('mark')).to_have_count(0)
                expect(line.locator('.rp-score')).to_have_text('用词 100.0 分')
                expect(line.locator('.rp-metric')).to_contain_text(f'小学词 {count}/{count}')
            expect(pg.locator('.rp-F .rp-metric')).to_contain_text('与原文差异 69.2%')
            expect(pg.locator('.rp-C mark')).to_have_count(4)
        pg.locator('article').screenshot(path=str(ROOT/'tmp/pdfs/report-f13.png'))
        pg.get_by_role('button',name='重置').click()
        total=pg.locator('.rp-bad').count()
        assert total and pg.locator('.rp-total').count()+total==144
        assert not pg.locator('.rp-A .rp-result,.rp-failed .rp-total').count()
        pg.get_by_role('button',name='只看不合格').click()
        assert pg.locator('article').evaluate_all("els=>els.length>0&&els.every(e=>e.querySelector('.rp-bad')&&e.querySelectorAll('.rp-line').length===5)")
        pg.fill('input[type=search]','F28')
        pg.reload()
        expect(pg.locator('article')).to_have_count(1)
        expect(pg.locator('.rp-F .rp-bad')).to_have_text('不合格')
        expect(pg.locator('.rp-F .rp-reason')).to_contain_text('上课')
        expect(pg.locator('.rp-F .rp-score')).to_be_visible()
        expect(pg.locator('.rp-F .rp-total')).to_have_count(0)
        expect(pg.get_by_role('button',name='只看不合格')).to_have_attribute('aria-pressed','true')
        pg.locator('article').screenshot(path=str(ROOT/'tmp/pdfs/report-f28.png'))
        pg.fill('input[type=search]','没有这句话123')
        expect(pg.locator('article')).to_have_count(0)
        pg.get_by_role('button',name='重置').click()
        expect(pg.locator('article')).to_have_count(36)
        pg.get_by_text('架构与方法 ↓').click()
        expect(pg.locator('#architecture')).to_contain_text('MySQL')
        pg.get_by_text('回到顶部 ↑').click()
        pg.route('**/api/report/latest*',lambda r:r.fulfill(status=503,body='{}'))
        pg.reload()
        expect(pg.locator('[role=alert]')).to_be_visible()
        expect(pg.locator('article')).to_have_count(0)
        pg.unroute('**/api/report/latest*')
        pg.get_by_role('button',name='重试').click()
        expect(pg.locator('article')).to_have_count(36)
        assert not errors,errors
        b.close()
        print('PASS Chrome -> React -> FastAPI -> MySQL, single report, legacy URLs, search, refresh, layout, appendix, HTTP failure/retry')

if __name__=='__main__':
    db=Store(test=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'backend') as path:
        db.data=Path(path)/'isolated'
        with db.server():expected=migrate(db)
        with db.server():
            verify_api(db,expected)
            from tests.version_check import check
            with serve(db) as url:
                chrome(url,expected[1])
                check(db,url)
        with db.server():
            from backend.experiments import catalog
            with db.connect() as c,c.cursor() as q:
                assert [r['version'] for r in catalog(q)]==[100,101,105,106,107,108]
