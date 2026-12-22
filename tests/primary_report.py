"""词表查询、试验记录导出和实际浏览器验收。"""
from html import escape as esc
from collections import Counter
import json
from playwright.sync_api import sync_playwright
from backend.primary_trial import Store,read,retrieve,tagfor,levels,DOCS,guide
from backend.primary_lex import OUT,REV
DEST=OUT/'primary-lexicon.html'
NAMES=['原提示','分级提示','分级＋短语']
def issues(r,k,m):
    if k=='teacher':return r['issues'][m]
    return [x for v in r['audit'][m].values() for x in v]
def stats(texts,lib):
    values=[levels(s,lib) for s in texts]
    freqs=Counter(l for a in values for w,l in a)
    return sum(freqs.values()),freqs[4],freqs[0]
def render(lib,rows):
    assert len(rows)==20 and [r['a'] for r in rows]==[s for _,a in DOCS for s in a]
    assert all(len(r[k])==3 and all(r[k]) for r in rows for k in ('teacher','student'))
    parts=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>小学毕业词库 · 查询与新闻改写试验</title>
    <style>
    *{box-sizing:border-box}body{font:16px/1.65 "Microsoft YaHei",system-ui,sans-serif;max-width:940px;margin:auto;padding:20px 12px 70px;color:#1b3040;background:#f5f6f3}
    h1{font-size:clamp(24px,4vw,36px);margin:6px 0}h2{font-size:21px;margin:18px 0 6px}p{margin:7px 0}a,small,summary{color:#176958}
    input,select,button{border-radius:6px;background:white;color:inherit;font:inherit;padding:8px 10px;max-width:100%;border:1px solid #afc6bf}
    button,summary{cursor:pointer}section,article{padding:18px;background:white;border:1px solid #dce4de;border-radius:12px;margin:16px 0}
    form,nav{display:flex;gap:6px;flex-wrap:wrap}input{flex:1;min-width:130px}button{background:#10624f;color:white}
    #result{display:block;background:#e7f4ee;padding:10px;margin:10px 0;border-radius:6px}
    table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}th,td{padding:7px 4px;border-bottom:1px solid #e4e9e8}td:first-child,th:first-child{text-align:left}
    nav{position:sticky;top:0;background:#f5f6f3ee;padding:10px 0;align-items:center}
    .row{margin:10px 0 0;border-top:1px solid #e3ebe7;padding-top:8px}.row p{font-size:18px;margin:2px 0}
    .note{color:#915314;font-size:14px}.source{font-size:19px;font-weight:bold}details{margin-top:10px}#num{margin-left:auto}
    @media(max-width:540px){section,article{padding:12px}table{font-size:13px}select{font-size:14px}nav{position:static}}
    </style><body><small>中文简化实验　/　大陆小学一至六年级</small>
    <h1>小学毕业词库查询</h1>
    <p>小学合计 <b>11,677</b> 个不同写法的词。按最早出现的学段分组，一至二年级 1,636 个，三至四年级 4,766 个，五至六年级 5,275 个。</p>
    <section><form><input id="word" aria-label="输入单个词" placeholder="输入一个词，如 完毕" value="完毕"><button>查词</button></form>
    <output id="result"></output>
    <p>可试“尚未”“运营”“施工方”“开放”。只查完整词形。小学与初中都出现的 111 个词保留全部级别，实际用法还要结合上下文判断。</p>
    <details><summary>来源与分级方法</summary>
    <p>按<a href="https://ncl.xmu.edu.cn/info/1017/2844.htm">厦门大学发布说明</a>，采用《义务教育常用词表（草案）》一至三级。另保留仅列为四级的 3,326 个词供查对，不计入小学词库。''',
    f'<a href="https://github.com/zispace/hanzi-words-cycb/tree/{REV}">第三方电子版</a>与原书统计略有出入。不能据此判定学生一定认识或不认识某个词。</p></details></section>',
    '''<h2>词表对新闻改写有多大帮助？</h2><p>同一批 20 个短句。原提示没有分级建议。分级组只提示初中词，短语组另外给出人工编写的口语表达。教师是 DeepSeek Flash，学生是已训练的 Qwen3.5-4B V1。此次只改变提示，未更新权重。</p>
    <section><table><tr><th>组别</th><th>中文词次</th><th>初中词次</th><th>未收录</th><th>待核句</th></tr>''']
    def line(label,texts,flags):
        n,h,u=stats(texts,lib)
        print(label,n,h,u,flags)
        parts.append(f'<tr><td>{label}</td><td>{n}</td><td>{h}</td><td>{u}</td><td>{flags}</td></tr>')
    line('原文',[r['a'] for r in rows],'—')
    for k,name in [('teacher','教师'),('student','学生')]:
        for m,label in enumerate(NAMES):
            line(name+' · '+label,[r[k][m] for r in rows],sum(bool(issues(r,k,m)) for r in rows))
    parts.append('''</table><p><b>读表提示</b>　原文仅有 4 个初中词次。第 4 句中，学生加上轮渡场景的短语建议后，才把“恢复运营”说成“重新开船”。但第 10 句中，教师把“乘客”缩小成“乘车的学生”，即使没有初中词也不能采用。复核建议仅作参考，不自动替换原文。</p><p>只统计中文分词，忽略数字、标点和专名括号，括号中的字照常查表。同一词出现多次会重复计数。初中词指只在四级出现的词。分词可能出错，词表未收录的常用词和专名不会自动算作难词。</p>
    <p>待核句是数字、格式、原意或可读性自动检查有提示的句子。学生输出由 DeepSeek 事后复核，不依赖教师给出改写。未命中提示时复用原提示结果。自动检查可能误报，样本较少，未做小学生阅读理解测试。</p></section>
    <h2>逐句对照</h2><nav><select id="who" aria-label="模型"><option value="student">Qwen3.5-4B V1</option><option value="teacher">DeepSeek Flash</option></select>
    <select id="topic" aria-label="篇目"><option value="">全部篇目</option>''')
    parts.extend('<option>'+esc(t)+'</option>' for t,_ in DOCS)
    parts.append('</select><span id="num"></span></nav>')
    def info(s):
        ls=levels(s,lib)
        hs='、'.join(dict.fromkeys(w for w,l in ls if l==4)) or '无'
        us='、'.join(dict.fromkeys(w for w,l in ls if not l)) or '无'
        return f'<small>初中词　{esc(hs)}　 /　未收录　{esc(us)}</small>'
    for i,r in enumerate(rows,1):
        parts.append(f'<article data-title="{esc(r["title"])}"><small>{i:02}　{esc(r["title"])}　/　原文</small><p class="source">{esc(r["a"])}</p>'+info(r['a']))
        for k in ('student','teacher'):
            parts.append(f'<div data-model="{k}">')
            for m,s in enumerate(r[k]):
                parts.append(f'<div class="row"><b>{NAMES[m]}</b><p>{esc(s)}</p>'+info(s))
                for x in issues(r,k,m):parts.append('<div class="note">待核　'+esc(x)+'</div>')
                parts.append('</div>')
            parts.append('</div>')
        parts.append('<details><summary>本句用词提示</summary>'+''.join(f'<p>{NAMES[m]}　{esc(s or "无")}</p>' for m,s in enumerate(r['hints']) if m)+'</details></article>')
    parts.append('<script>const dict='+json.dumps(lib,ensure_ascii=False).replace('<','\\u003c')+''';
    const el=id=>document.getElementById(id);
    function lookup(ev){if(ev)ev.preventDefault();let w=el('word').value.trim(),ls=Object.hasOwn(dict,w)?dict[w]:null;
    el('result').textContent=!w?'请输入一个词':w+'　'+(ls?ls.map(x=>['','一级 · 小学一至二年级','二级 · 小学三至四年级','三级 · 小学五至六年级','四级 · 初中一至三年级'][x]).join('　/　'):'未收录，不能据此认定超纲');}
    function filter(){let n=0;for(let a of document.querySelectorAll('article')){a.hidden=!!el('topic').value&&el('topic').value!==a.dataset.title;if(!a.hidden)n++}
    for(let m of document.querySelectorAll('[data-model]'))m.hidden=m.dataset.model!==el('who').value;
    el('num').textContent=n+' 句';}
    document.querySelector('form').onsubmit=lookup;el('word').oninput=lookup;el('who').onchange=filter;el('topic').onchange=filter;lookup();filter()
    </script></body></html>''')
    DEST.write_text(''.join(parts),encoding='utf8')
def verify():
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(offline=True)
        page.goto(DEST.as_uri())
        for w in [360,1000]:
            page.set_viewport_size(dict(width=w,height=820))
            page.reload()
            for word,expect in [('完毕','小学五至六年级'),('尚未','初中'),('施工方','未收录'),('开放','一级'),('','请输入')]:
                page.fill('#word',word)
                page.click('button')
                assert expect in page.inner_text('#result')
            page.select_option('#topic','')
            for m in ('teacher','student'):
                page.select_option('#who',m)
                assert page.locator('.row:visible').count()==60
            page.select_option('#topic','轮渡')
            assert page.locator('article:visible').count()==2
            assert not page.locator('article:visible .row:visible').filter(has_text='语境）').count()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            print('Chrome OK',w)
        b.close()
if __name__=='__main__':
    with Store().server() as db:
        lib=read(db)
        rows=retrieve(db,tagfor(lib))
    render(lib,rows)
    verify()
