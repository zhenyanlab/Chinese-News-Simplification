"""隔离数据下创建、同号重发、跨号隔离、过期提交和实际网页刷新。"""
from copy import deepcopy
from backend.experiments import publish,catalog,load
from backend.rescore import verified
from backend.quality import attach
from backend.process_format import ROOT,sha
from playwright.sync_api import sync_playwright,expect
import httpx

def check_calibration(pg,calibration):
    area=pg.locator('.rp-calibration')
    if not calibration:
        expect(area).to_have_count(0)
        return
    before,after=calibration['held_base'],calibration['held_new']
    expect(area).to_contain_text(f"漏判错误 {before['missed']} → {after['missed']} 句")
    expect(pg.locator('.rp-G .rp-label').first).to_contain_text('语义校准')
    expect(area.locator('div.rp-missed')).to_have_count(after['missed'])
    area.locator('summary').click()
    expect(area.locator('.rp-pair')).to_have_count(after['pairs'])
    for node,item in zip(area.locator('.rp-pair').all(),calibration['cases'],strict=True):
        for key in ('original','good','bad'):expect(node).to_contain_text(item[key])
        assert node.locator('strong').all_text_contents()==[str(v) for pair in zip(item['held_base'],item['held_new']) for v in pair]
    area.locator('summary').click()

def check(db,url):
    assert db.db.endswith('_test')
    with db.connect() as c,c.cursor() as q:
        _,v,_,d=verified(q)
        groups=v['latest']
        attach(q,groups,d)
    pairs=[dict(i=i,split='valid' if i<20 else 'train') for i in range(120)]
    config=dict(data_sha=sha(pairs),models={k:dict(train=100,valid=20,lr=1e-5,seed=314,batch=4,adapter_sha=k*20) for k in ('sft','dpo')})
    first,n=publish(db,100,config,pairs,groups)
    assert publish(db,100,config,pairs,groups)==(first,1)
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        pg=b.new_page()
        pg.goto(url+'/report')
        version=pg.get_by_label('实验版本')
        expect(version).to_have_value('100')
        pg.get_by_role('button',name='＋ 新增版本').click()
        expect(pg.get_by_label('目标版本')).to_have_value('101')
        pg.get_by_role('button',name='创建版本').click()
        expect(version).to_have_value('101')
        expect(pg.locator('.rp-experiments')).to_contain_text('复制自 100')
        pg.reload()
        expect(version).to_have_value('101')
        assert 'version=101' in pg.url
        with db.connect() as c,c.cursor() as q:
            assert [x['digest'] for x in catalog(q)]==[first,first]
        second,n=publish(db,100,dict(config,trial='second'),pairs,groups,expected=1)
        assert n==2 and first!=second
        try:publish(db,100,config,pairs,groups,expected=1)
        except ValueError:pass
        else:raise AssertionError('过期更新')
        for number,expected in ((100,second),(101,first)):
            reply=httpx.get(url+'/api/report/latest?version='+str(number)).json()
            assert reply['digest']==expected and reply['groups']==groups
        assert httpx.get(url+'/api/report/latest?version=102').status_code==404
        req=dict(source=100,version=101,digest=second)
        assert httpx.post(url+'/api/experiments',json=req).status_code==409
        assert httpx.post(url+'/api/experiments',json=dict(req,version=0)).status_code==422
        assert httpx.post(url+'/api/experiments',json=dict(req,digest=first,version=102)).status_code==409
        version.select_option('100')
        expect(pg.locator('article')).to_have_count(36)
        pg.get_by_role('button',name='＋ 新增版本').click()
        pg.get_by_label('目标版本').fill('101')
        pg.get_by_role('button',name='确认覆盖 101').click()
        expect(version).to_have_value('101')
        expect(pg.locator('.rp-experiments')).to_contain_text('复制自 100')
        with db.connect() as c,c.cursor() as q:
            assert [x['generation'] for x in catalog(q)]==[2,2]
            assert [x['digest'] for x in catalog(q)]==[second,second]
            assert load(q,first)[0]==config
            q.execute('SELECT COUNT(*) FROM experiment_history')
            assert q.fetchone()==(4,)
        # 只在隔离测试库构造第六行。模拟已完成的 GRPO 实验。
        six=deepcopy(groups)
        for g in six:
            g['rows'].append(dict(g['rows'][-1],code='G'))
        cfg=deepcopy(config)
        cfg['models']['grpo']=dict(parent_sha='wrong',data_sha=cfg['data_sha'],adapter_sha='g'*64,group=4,updates=26,lr=5e-6,beta=.025)
        try:publish(db,101,cfg,pairs,six,expected=2)
        except ValueError:pass
        else:raise AssertionError('接受错误起点')
        cfg['models']['grpo']['parent_sha']=cfg['models']['sft']['adapter_sha']
        try:publish(db,101,cfg,pairs,groups,expected=2)
        except ValueError:pass
        else:raise AssertionError('漏掉 G 行')
        cfg['models']['grpo']['replacement_bonus']=.24
        cfg['models']['sft']['data_sha']=cfg['data_sha']
        cfg['models']['grpo'].update(train=100,focus=dict(baseline=102,unique=67,classic=20))
        cfg['models']['grpo']['calibration']=dict(
            dev_new=dict(pairs=1),held_base=dict(missed=1,rejected=0,correct=0,pairs=1),
            held_new=dict(missed=0,rejected=0,correct=1,pairs=1),
            cases=[dict(tag='平均',original='每天平均有五人。',good='平均一天有五人。',bad='每天都有五人。',held_base=[4,3],held_new=[4,2])])
        cfg['replacement_audit']=dict(results=[dict(swaps=i,changed=i,failed=0,copies=0) for i in (0,1)])
        for g in six:g['rows'][-1]['replacements']=[]
        six[0]['rows'][-1]['replacements']=[['尚未','还没有']]
        cfg['rubric']={r['code']+str(g['id']):dict(r['review'],fact='核对事实',targets=['尚未'],hits=[],added=[]) for g in six for r in g['rows'][1:]}
        d3,n=publish(db,101,cfg,pairs,six,expected=2)
        assert n==3
        pg.reload()
        expect(pg.locator('.rp-content')).to_have_count(216)
        expect(pg.locator('.rp-G .rp-label').first).to_contain_text('SFT + GRPO')
        expect(pg.locator('.rp-replacement')).to_contain_text('有效替换 0 → 1 处')
        expect(pg.locator('.rp-corpus')).to_contain_text('覆盖 67 个不同难词')
        check_calibration(pg,cfg['models']['grpo']['calibration'])
        expect(pg.locator('.rp-targets')).to_have_count(180)
        pg.get_by_role('button',name='查看原评分').click()
        expect(pg.locator('.rp-targets')).to_have_count(0)
        pg.get_by_role('button',name='返回事实与简化评分').click()
        expect(pg.locator('.rp-targets').first).to_contain_text('核对事实')
        expect(pg.locator('.rp-swaps').first).to_contain_text('尚未 → 还没有')
        pg.fill('input[type=search]','G28')
        pg.locator('.rp-only').click()
        pg.reload()
        expect(pg.locator('.rp-G .rp-bad')).to_be_visible()
        expect(pg.locator('.rp-swaps')).to_contain_text('语义不合格')
        expect(pg.locator('.rp-G .rp-total')).to_have_count(0)
        version.select_option('100')
        expect(pg.locator('.rp-empty')).to_contain_text('未找到')
        pg.get_by_role('button',name='重置').click()
        expect(pg.locator('.rp-content')).to_have_count(180)
        expect(pg.locator('.rp-replacement,.rp-swaps')).to_have_count(0)
        check_calibration(pg,None)
        with db.connect() as c,c.cursor() as q:
            assert [x['digest'] for x in catalog(q)]==[second,d3]
        b.close()
    print('PASS Chrome create, version overwrite, DB isolation, stale guard, prior snapshot')

def live(db,url):
    with db.connect() as c,c.cursor() as q:
        choices=catalog(q)
        snap={str(x['version']):load(q,x['digest']) for x in choices}
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        pg=b.new_page(viewport={'width':1080,'height':960})
        pg.goto(url+'/report')
        sel=pg.get_by_label('实验版本')
        expect(sel).to_have_value('100')
        for number,(_,groups) in snap.items():
            sel.select_option(number)
            rubric=snap[number][0].get('rubric')
            if rubric:
                expect(pg.locator('.rp-targets')).to_have_count(180)
                expect(pg.locator('.rp-A .rp-targets')).to_have_count(0)
                for g in groups:
                    for r in g['rows'][1:]:
                        key=r['code']+str(g['id'])
                        node=pg.locator(f'article[data-id="{g["id"]}"] .rp-{r["code"]}')
                        expect(node.locator('.rp-targets')).to_contain_text(rubric[key]['fact'])
                assert pg.locator('.rp-total').all_text_contents()==[f"综合 {rubric[r['code']+str(g['id'])]['total']:.1f} 分" for g in groups for r in g['rows'][1:] if not rubric[r['code']+str(g['id'])]['failed']]
                pg.get_by_role('button',name='查看原评分').click()
                expect(pg.locator('.rp-targets')).to_have_count(0)
            rows=[r for g in groups for r in g['rows']]
            expect(pg.locator('.rp-content')).to_have_count(len(rows))
            if 'grpo' in snap[number][0]['models']:
                expect(pg.locator('.rp-G .rp-label')).to_have_count(36)
                expect(pg.locator('.rp-G .rp-label').first).to_contain_text('SFT + GRPO')
                expect(pg.locator('.rp-compare')).to_contain_text('G · SFT + GRPO')
            assert pg.locator('.rp-content').all_text_contents()==[''.join(w for w,f in r['parts']) for r in rows]
            assert pg.locator('.rp-failed .rp-code').all_text_contents()==[r['code']+str(g['id']) for g in groups for r in g['rows'] if r.get('review',{}).get('failed')]
            assert pg.locator('.rp-total').all_text_contents()==[f"综合 {r['review']['total']:.1f} 分" for r in rows if r.get('review') and not r['review']['failed']]
            for w in [320,390,720,1080]:
                pg.set_viewport_size(dict(width=w,height=960))
                assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth')
            calibration=snap[number][0]['models'].get('grpo',{}).get('calibration')
            check_calibration(pg,calibration)
            audit=snap[number][0].get('replacement_audit')
            if not audit:
                expect(pg.locator('.rp-replacement,.rp-swaps')).to_have_count(0)
                continue
            focus=snap[number][0]['models']['grpo'].get('focus')
            if focus:
                expect(pg.locator('.rp-corpus')).to_contain_text(f"覆盖 {focus['unique']} 个不同难词")
                expect(pg.locator('.rp-replacement')).to_contain_text(f"版本 {focus['baseline']} → 本次实验")
                expect(pg.locator('.rp-G .rp-label').first).to_contain_text('专项语料')
            else:expect(pg.locator('.rp-corpus')).to_have_count(0)
            old,new=audit['results']
            expect(pg.locator('.rp-replacement')).to_contain_text(f"有效替换 {old['swaps']} → {new['swaps']} 处")
            expect(pg.locator('.rp-swaps')).to_have_count(len(groups))
            for g,node in zip(groups,pg.locator('.rp-swaps').all(),strict=True):
                for src,dst in g['rows'][-1]['replacements']:
                    expect(node).to_contain_text(src+' → '+dst)
            example=next((g for g in groups if g['rows'][-1]['replacements']),groups[0])
            pg.fill('input[type=search]','G'+str(example['id']))
            pg.reload()
            expect(pg.locator('article')).to_have_count(1)
            expect(pg.locator('.rp-G .rp-label')).to_contain_text('难词替换奖励')
            expect(pg.locator('.rp-swaps')).to_be_visible()
            if rubric:
                expect(pg.locator('.rp-targets')).to_have_count(5)
                expect(pg.get_by_role('button',name='查看原评分')).to_be_visible()
            if calibration:
                check_calibration(pg,calibration)
                pg.screenshot(path=str(ROOT/f'tmp/pdfs/calibration-{number}.png'))
            pg.locator('article').screenshot(path=str(ROOT/f'tmp/pdfs/grpo-{number}.png'))
            pg.get_by_role('button',name='重置').click()
        if '101' in snap and 'grpo' in snap['101'][0]['models']:
            sel.select_option('101')
            pg.fill('input[type=search]','G21')
            pg.reload()
            expect(pg.locator('.rp-G .rp-code')).to_have_text('G21')
            expect(pg.locator('article')).to_have_count(1)
            pg.locator('article').screenshot(path=str(ROOT/'tmp/pdfs/grpo-101.png'))
            pg.get_by_role('button',name='重置').click()
        sel.select_option('100')
        expect(pg.locator('.rp-overview')).to_be_visible()
        pg.select_option('[aria-label="选择篇目"]','小区充电桩')
        pg.fill('input[type=search]','F20')
        pg.locator('.rp-only').click()
        pg.reload()
        expect(pg.locator('.rp-F .rp-bad')).to_be_visible()
        expect(pg.locator('.rp-F .rp-reason')).to_contain_text('可能')
        expect(pg.locator('.rp-F .rp-total')).to_have_count(0)
        pg.screenshot(path=str(ROOT/'tmp/pdfs/report-100.png'),full_page=True)
        sel.select_option('original')
        expect(pg.locator('.rp-F .rp-total')).to_be_visible()
        assert 'q=F20' in pg.url and 'failed=1' in pg.url
        b.close()
    print('PASS live versions, grades, same filters, mobile, reload')
