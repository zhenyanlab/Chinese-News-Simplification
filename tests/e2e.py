"""隔离 MySQL 上的接口回归与实际浏览器测试。"""
import sys,threading,time,uuid,tempfile,socket
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
from fastapi.testclient import TestClient
from backend.core import ROOT,client
from backend.app import create
from backend.db import Store
from tests.test_zh import response

def integration(db):
    def fail(stage,payload):raise RuntimeError('模拟服务中断')
    key=uuid.uuid4().hex
    data={'id':key,'text':'今天来了3人。'}
    with TestClient(create(db,fail)) as c:
        for payload in [dict(data,text=' '),dict(data,text='abc'),dict(data,names=['张三']),dict(data,level=9)]:
            assert c.post('/api/news',json=payload).status_code==422
        assert c.post('/api/news',json=data).status_code==502 and db.get(key) is None
        assert c.get('/api/words/2').status_code==404
    def fake(stage,payload):
        return response(stage,payload) or {'rows':[{'id':1,'text':'今天来了4人。'}]}
    def broken(stage,payload):
        if stage=='reading':return {'rows':[]}
        return fake(stage,payload)
    with TestClient(create(db,broken)) as c:
        assert c.post('/api/news',json=data).status_code==502 and db.get(key) is None
    with TestClient(create(db,fake)) as c:
        assert c.post('/api/news',json=data).json()['status']=='blocked'
        assert c.post('/api/news',json=data).json()['id']==key
        assert c.put('/api/news/'+key,json={'version':0,'verdict':'accepted'}).status_code==409
        assert c.post('/api/news',json=dict(data,text='新的例子。')).status_code==409
        assert db.get(key)['version']==0 and len(db.history())==1
    with TestClient(create(db,fake,lambda lines:[])) as c:
        new_id=uuid.uuid4().hex
        assert c.post('/api/news',json=dict(data,id=new_id,compare=True)).status_code==502
        assert db.get(new_id) is None
    print('PASS API simulated errors, idempotency, conflicts')

def browser_test(db,ask):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(create(db,ask),log_level='error'))
        worker=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        worker.start()
        try:
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            assert server.started
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome',headless=True)
                page=browser.new_page()
                page.goto(url)
                expect(page.locator('article')).to_have_count(1)
                expect(page.locator('article .warn').first).to_be_visible()
                expect(page.get_by_role('button',name='人工通过')).to_be_disabled()
                page.locator('main > details summary').click()
                text=['[通知]青山小学将于9月1日开学。','学生无需提前到校。']
                expect(page.get_by_role('checkbox')).to_be_checked()
                page.get_by_label('新闻原文').fill(''.join(text))
                page.get_by_placeholder('如 北京大学、李明').fill('青山小学')
                page.get_by_text('预览分句',exact=True).click()
                text[0]='“通知”青山小学将于9月1日开学。'
                expect(page.locator('main > details li')).to_have_text([text[0].replace('青山小学','[青山小学]'),text[1]])
                with page.expect_response(lambda r:r.url.endswith('/api/news') and r.request.method=='POST',timeout=280000) as resp:
                    page.get_by_text('开始简化',exact=True).click()
                row=resp.value.json()
                assert row.get('status')=='ready',row.get('detail',row.get('rows'))
                assert row==db.get(row['id'])
                assert row['pipeline']==2 and '[青山小学]' in row['rows'][0]['b']
                assert all(r['facts'] and r['checks']==dict(rules=[],meaning=[],reading=[]) for r in row['rows'])
                def verify():
                    expect(page.locator('article b')).to_have_text(['A1','B1','C1','E1','A2','B2','C2','E2'])
                    expect(page.locator('.a span')).to_have_text(text)
                    expect(page.locator('.b span')).to_have_text([r['b'] for r in row['rows']])
                    assert row['student']['adapter']=='compare-v1-4b-answer'
                    assert row['student']['name']=='Qwen3.5-4B'
                    expect(page.locator('.e span')).to_have_text([r['e'] for r in row['rows']])
                    assert all(r['e'].strip() and r['e_raw'].strip() for r in row['rows'])
                    assert page.evaluate('[...document.querySelectorAll("article")].every(el=>el.querySelector(".c").getBoundingClientRect().bottom<=el.querySelector(".e").getBoundingClientRect().top)')
                    expect(page.locator('.c span')).to_have_text([r['c'] for r in row['rows']])
                    assert all(r['c'].strip() for r in row['rows'])
                    from backend.process_format import INSTRUCTION,sha,parse
                    assert row['student']['prompt_sha']==sha(INSTRUCTION)
                    for r in row['rows']:
                        for k in ('c','e'):
                            assert parse(r[k+'_raw'])==(r[k],'','仅改写')
                            assert '改写：' not in r[k] and '改写:' not in r[k]
                    assert page.evaluate('[...document.querySelectorAll("article")].every(el=>el.querySelector(".b").getBoundingClientRect().bottom<=el.querySelector(".c").getBoundingClientRect().top)')
                    detail=page.locator('article .inspection').first
                    detail.locator('summary').click()
                    expect(detail.locator('li')).to_have_text(row['rows'][0]['facts'])
                    expect(detail.locator('.checks')).to_contain_text('可读性')
                    expect(detail.locator('small')).to_contain_text('最长一句')
                    assert page.evaluate('[...document.querySelectorAll("article")].every(el=>el.querySelector(".a").getBoundingClientRect().bottom<=el.querySelector(".b").getBoundingClientRect().top)')
                verify()
                page.get_by_role('button',name='人工通过').click()
                expect(page.locator('header .tag')).to_contain_text('人工通过')
                assert db.get(row['id'])['verdict']=='accepted'
                assert page.request.put(url+'/api/news/'+row['id'],data={'version':0,'verdict':'pending'}).status==409
                page.reload()
                verify()
                expect(page.locator('header .tag')).to_contain_text('人工通过')
                from backend.export import render
                html,txt=render(db.get(row['id']))
                assert 'E1　'+row['rows'][0]['e'] in txt
                assert 'Qwen3.5-4B' in html
                page.set_viewport_size({'width':390,'height':840})
                assert page.evaluate("document.body.scrollWidth<=innerWidth")
                browser.close()
                print('PASS Chrome -> FastAPI -> Flash + 4B base + 4B LoRA -> MySQL -> A/B/C/E display, review, stale version, reload')
        finally:
            server.should_exit=True
            worker.join(timeout=10)
if __name__=='__main__':
    real=client(sys.stdin.readline().strip())
    stages=[]
    def ask(stage,data):
        stages.append(stage)
        return real(stage,data)
    db=Store(test=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'backend') as d:
        db.data=Path(d)/'mysql'
        with db.server():
            integration(db)
            browser_test(db,ask)
            print("Live stages",stages)
            assert stages in [["understand"]+["rewrite","meaning","reading"]*i for i in (1,2)]
