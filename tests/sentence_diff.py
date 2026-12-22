"""固定原文、固定小学词库。逐条单独计量，保留分词证据。"""
import re,csv,unicodedata
from functools import lru_cache
from backend.report_metrics import tokenizer,norm,diff,pct,measure
from tests.score_primary import dataset,LABELS,levels,OUT,esc,sync_playwright
from backend.core import validate
PAGE=OUT/'sentence-diff.html'
DATA=OUT/'sentence-diff.csv'
def fmt(v):return f'{v:.1f}%'
def names(ws):return '、'.join(ws) or '无'
def seg(x):
    return ' / '.join(w+('〔未收录〕' if not l else '〔初中〕' if l==4 else '') for w,l in x['terms'])
def render(lib,rs):
    @lru_cache(None)
    def lookup(s):return measure(s,lib)
    pieces=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>逐句测试 · 原文与小学词库</title>
    <style>
    *{box-sizing:border-box}body{margin:auto;padding:22px 14px 80px;max-width:940px;background:#f3f6f5;color:#1b3541;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif}
    h1{font-size:clamp(23px,4vw,34px);margin:5px 0}p{margin:5px 0}summary,small{color:#29645e}summary,button{cursor:pointer}
    nav{display:flex;gap:6px;flex-wrap:wrap;align-items:center;background:#f3f6f5f7;position:sticky;top:0;padding:10px 0;z-index:1}
    select,button{background:white;max-width:100%;padding:8px;border:1px solid #afc9c4;border-radius:7px;font:inherit;color:inherit}
    #model{color:white;background:#105e56}#count{margin-left:auto}article{border:1px solid #d2e0dc;background:white;border-radius:12px;padding:16px;margin:13px 0}
    .line{font-size:19px;display:grid;grid-template-columns:52px 1fr;gap:8px;margin:6px 0}.line b{font-size:15px;color:#566c76;padding-top:3px}.line.out b{color:#00705e}
    .body{border-top:1px solid #e2eae8;padding-top:7px;margin-top:10px}.stats{display:grid;grid-template-columns:1fr 1.18fr 1fr;gap:6px;margin:12px 0;font-variant-numeric:tabular-nums}
    .stats div{background:#eff4f5;border-radius:7px;padding:10px}.stats div:last-child{background:#e2f5ec}.stats b{display:block;font-size:22px}.stats span,.terms{font-size:14px;color:#45616c}
    .terms{padding:4px 0;overflow-wrap:anywhere}.flag{color:#952e12;background:#fff0e5;border-radius:6px;padding:8px;margin-top:8px}
    details{margin-top:8px}header{font-size:14px;color:#476578}em{font-style:normal;font-weight:700;color:#136b5a}
    @media(max-width:610px){article{padding:11px}body{padding:10px 8px}.stats{grid-template-columns:1fr 1fr}.stats div:last-child{grid-column:1/-1}.stats b{font-size:18px}.stats span{font-size:13px}select,button{font-size:14px}.line{grid-template-columns:42px 1fr;font-size:17px}nav{position:static}}
    </style><body><small>中文简化　/　20 句实测　/　小学一至六年级词库</small><h1>每句改了多少？用词有多简单？</h1>
    <p>每个结果只和对应的原文、同一份 11,677 词小学词库比较。<em>用词分</em>是改写中小学词的占比，满分 100。字面改动率单独显示，改动多不会加分。</p>
    <details><summary>如何计算与核对</summary>
    <p>原文差异度按字符编辑距离计算。增加、删除、替换一个字符各计一次，除以两句中较长的字符数。忽略标点、空格和专名方括号，保留其中的文字及数字。数字、单位另做规则检查。</p>
    <p>词库差异度为（仅见于初中的词次＋未收录的词次）÷ 中文总词次。用词分为 100 × 小学词次 ÷ 中文总词次。变化量按未取整的两次得分计算。逐句用 jieba 0.42.1 分词，关闭新词猜测。统一把“何时能”“出示证件”分开，把“充电桩”“候车区”作为完整名词。按词次统计，重复计数，忽略标点和数字，保留专名。词形跨级取最早一级。每条均可查看实际分词。</p>
    <p>未收录可能是专名、常用词或分词偏差，不等于超纲。用词分不衡量语义是否准确。橙色提示来自此前的逐句 AI 复核或数字规则，不参与用词分。小学词库取《义务教育常用词表（草案）》电子整理版一至三级。</p></details>
    <nav><select id="model" aria-label="模型"><option value="1">Qwen3.5-4B V1</option><option value="0">DeepSeek Flash</option></select>
    <select id="mode" aria-label="提示"><option value="2">分级＋短语</option><option value="1">仅分级</option><option value="0">原提示</option><option value="all">并看三种提示</option></select>
    <select id="topic" aria-label="场景"><option value="">全部场景</option>''']
    pieces.extend('<option>'+esc(r['title'])+'</option>' for r in rs[::12])
    pieces.append('</select><button>重置</button><b id="count"></b></nav>')
    export=[]
    for r in rs:
        a,b=r['a'],r['b']
        x,y=lookup(a),lookup(b)
        n,d=diff(a,b)
        g=r['g']
        ch=pct(n,d)
        delta=y['cover']-x['cover']
        issue='语义待核　'+r['note'] if r['bad'] else ''
        if any('数字' in z for z in validate(a,b,[])):issue+=' 数字或单位有变化'
        if g==0:
            pieces.append(f'<article data-title="{esc(r["title"])}"><header>第 {r["i"]:02} 句　·　{esc(r["title"])}</header><div class="line"><b>原文</b><span>{esc(a)}</span></div>')
        pieces.append(f'''<div class="body" data-model="{g//3}" data-mode="{g%3}"><small>{LABELS[g]}</small>
        <div class="line out"><b>改写</b><span>{esc(b)}</span></div>
        <div class="stats"><div>原文差异度<b>{fmt(ch)}</b><span>编辑 {n} 次，较长句 {d} 字符</span></div>
        <div>词库差异度<b>{fmt(100-x["cover"])} → {fmt(100-y["cover"])}</b><span>原文 → 改写，越低越接近词库</span></div>
        <div>用词分 · 原文 → 改写<b>{x["cover"]:.1f} → {y["cover"]:.1f}</b><span>变化 {delta:+.1f} 分</span></div></div>
        <div class="terms">原文　小学词 {x["inside"]}/{x["total"]}　·　初中词　{esc(names(x["four"]))}　·　未收录　{esc(names(x["unknown"]))}</div>
        <div class="terms">改写　小学词 {y["inside"]}/{y["total"]}　·　初中词　{esc(names(y["four"]))}　·　未收录　{esc(names(y["unknown"]))}</div>''')
        if issue:pieces.append(f'<div class="flag">{esc(issue)}</div>')
        pieces.append(f'<details><summary>查看分词和评语</summary><p>原文　{esc(seg(x))}</p><p>改写　{esc(seg(y))}</p><p>评语　{esc(r["note"])}</p></details></div>')
        if g==5:pieces.append('</article>')
        export.append([r['i'],r['title'],LABELS[g],a,b,n,d,fmt(ch),fmt(100-x['cover']),fmt(100-y['cover']),round(x['cover'],1),round(y['cover'],1),round(delta,1),names(x['four']),names(y['four']),names(x['unknown']),names(y['unknown']),seg(x),seg(y),issue,r['note']])
        if g==5:print(r['i'],fmt(ch),fmt(100-y['cover']),round(x['cover'],1),round(y['cover'],1),names(y['unknown']))
    with DATA.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow('题号 场景 模型及提示 原文 改写 编辑距离 较长句长度 原文差异度 原文词库差异度 改写词库差异度 原文用词分 改写用词分 分数变化 原文初中词 改写初中词 原文未收录 改写未收录 原文分词 改写分词 风险提示 评语'.split())
        w.writerows(export)
    pieces.append('''<script>
    const model=document.getElementById('model'),mode=document.getElementById('mode'),topic=document.getElementById('topic');
    function show(){let count=0;for(const art of document.querySelectorAll('article')){
    art.hidden=!!topic.value&&art.dataset.title!==topic.value;if(!art.hidden)count++;
    for(const el of art.querySelectorAll('.body'))el.hidden=el.dataset.model!==model.value||(mode.value!=='all'&&el.dataset.mode!==mode.value)
    }document.getElementById('count').textContent=count+' 句'}
    for(const field of [model,mode,topic])field.onchange=show;
    document.querySelector('button').onclick=()=>{model.value='1';mode.value='2';topic.value='';show()};show()
    </script></body></html>''')
    PAGE.write_text(''.join(pieces),encoding='utf8')
def check(rs):
    assert diff('甲，乙。','[甲]乙')==(0,2) and diff('甲乙','乙丙')==(2,2) and diff('8天','10天')==(2,3)
    assert measure('开放。',{'开放':[1,3]})['cover']==100
    assert [w for w,l in measure('何时能出示证件',{})['terms']]==['何时','能','出示','证件']
    assert all(not {'比原','这比原','前装','何时能','出示证件'} & {w for w,l in measure(r[k],{})['terms']} for r in rs for k in ('a','b'))
    with DATA.open(encoding='utf-8-sig') as f:data=list(csv.DictReader(f))
    assert len(data)==120
    for d,r in zip(data,rs,strict=True):
        assert d['原文']==r['a'] and d['改写']==r['b']
        assert abs(float(d['改写词库差异度'][:-1])+float(d['改写用词分'])-100)<.11
        if r['a']==r['b']:assert d['原文差异度']=='0.0%' and float(d['分数变化'])==0
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page(offline=True)
        page.goto(PAGE.as_uri())
        for width in [360,1080]:
            page.set_viewport_size(dict(width=width,height=900))
            page.reload()
            assert page.locator('.body:visible').count()==20
            for g in range(6):
                page.select_option('#model',str(g//3))
                page.select_option('#mode',str(g%3))
                assert page.locator('.out:visible span').all_text_contents()==[r['b'] for r in rs[g::6]]
                assert page.locator('.body:visible .stats div:first-child b').all_text_contents()==[d['原文差异度'] for d in data[g::6]]
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.select_option('#topic','轮渡')
            page.select_option('#mode','all')
            assert page.locator('.body:visible').count()==6
            page.locator('article:visible summary:visible').last.click()
            assert '重新开船' in page.locator('article:visible').last.inner_text()
            page.click('button')
            assert page.locator('.body:visible').count()==20
            print('Chrome',width,'OK')
        browser.close()
if __name__=='__main__':
    lib,rs=dataset()
    render(lib,rs)
    check(rs)
