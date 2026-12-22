from tests.score_primary import *
DEST=OUT/'primary-scores.html'
CSV=OUT/'primary-scores.csv'
STYLE="""body{max-width:980px;padding:20px 12px 80px;background:#f3f6f5;color:#163442;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif;margin:auto}
*{box-sizing:border-box}small,summary{color:#126454}h1{font-size:clamp(24px,4vw,35px);margin:6px 0}h2{font-size:20px;margin:3px 0 10px}p{margin:6px 0}article,section{background:white;border:1px solid #d3e0dc;border-radius:12px;margin:16px 0;padding:18px}
table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}td,th{padding:8px 4px;border-bottom:1px solid #dce5e0}td:first-child,th:first-child{text-align:left}tr.best{background:#e4f4ed;font-weight:bold}
nav{position:sticky;top:0;background:#f3f6f5fa;display:flex;gap:7px;flex-wrap:wrap;align-items:center;padding:10px 0}select,button{font:inherit;padding:8px;border-radius:6px;background:white;border:1px solid #9bbab4;color:inherit;max-width:100%}
button,summary{cursor:pointer}#qty{margin-left:auto}header{display:flex;align-items:center;gap:8px;flex-wrap:wrap}strong{color:#126454;margin-left:auto}div.row{border-top:1px solid #dce5e0;padding:14px 0 10px}div.row p{font-size:19px}div.bad strong,div.bad b{color:#a43e22}
.note{color:#455864;margin-top:5px;font-size:15px}.parts{font-size:14px;color:#54747c}.intro{background:#134e4a;color:white;padding:16px;border-radius:9px}details{margin-top:12px}
@media(max-width:600px){section,article{padding:12px}table{font-size:13px}td,th{padding:7px 2px}select,button{font-size:14px}nav{position:static}h2{font-size:18px}div.row p{font-size:17px}}"""
def render(lib,rs):
    def tags(r):return '、'.join(w for w,l in levels(r['b'],lib) if l==4) or '无'
    with CSV.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['题号','场景','组别','原文','实际输出','原意40','用词25','句法15','易读15','格式5','原始合计','语义不合格','最终得分','初中词','评分理由'])
        for r in rs:w.writerow([r['i'],r['title'],LABELS[r['g']],r['a'],r['b'],*r['pts'],sum(r['pts']),'是' if r['bad'] else '否',r['value'],tags(r),r['note']])
    av=aggregate(rs)
    parts=['<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>中文简化 · 120 条结果评分</title><style>',STYLE,
    '''</style><body><small>小学毕业词库试验　/　20 句 × 6 组</small><h1>哪种提示让新闻更好懂？</h1>
    <p class="intro">Qwen 加上短语建议后，平均分从 90.00 升到 93.55。与原提示逐句比较，8 句提高，10 句持平，2 句下降。只加分级提示，平均分没有提高。</p>
    <section><h2>六组实测结果</h2><table><tr><th>模型与提示</th><th>均分</th><th>用词 / 25</th><th>语义失真</th></tr>''']
    for j,(avg,n,pts) in enumerate(av):
        cls='best' if j%3==2 else ''
        parts.append(f'<tr class="{cls}"><td>{LABELS[j]}</td><td>{avg:.2f}</td><td>{pts[1]:.2f}</td><td>{n} / 20</td></tr>')
    parts.append('''</table>
    <p>DeepSeek 的短语组均分最高，但第 10 句把乘客限定成了学生。两种模型的短语组只差 0.30 分，样本太少，不能据此断定谁更强。</p>
    <details><summary>评分方法与局限</summary><p>我按已保存的真实输出逐句评阅。同一题中，相同答案共用分数。原意 40 分看主体、范围、数量、时态和条件。用词 25 分参考小学词表和日常表达，未收录不会自动扣分。句法 15 分看是否拆开难懂的结构。易读 15 分看衔接和指代。格式 5 分看正文与专名标记。</p>
    <p>本次按严格口径，新增事实、把目的说成保证、把条件说成现状或改变适用对象，判为语义不合格，最终分最高 59。均分包含这些低分。普通名词误标为专名扣 2 分。原句已清楚时可以不改。</p>
    <p>这是 AI 评阅，含主观判断。20 句来自 10 个短场景，部分提示针对本批场景编写。没有小学生参与阅读测试。分级按《义务教育常用词表（草案）》电子整理版，同形词取最低级。四级词用 jieba 分词后统计，可能有切分偏差。</p></details></section>
    <nav><select id="model" aria-label="模型"><option value="">两种模型</option><option value="1">Qwen3.5-4B V1</option><option value="0">DeepSeek Flash</option></select>
    <select id="cond" aria-label="提示"><option value="">全部提示</option><option value="0">原提示</option><option value="1">分级</option><option value="2">分级＋短语</option></select>
    <select id="case" aria-label="场景"><option value="">全部场景</option>''')
    parts.extend(f'<option>{esc(r["title"])}</option>' for r in rs[::12])
    parts.append('''</select><label><input type="checkbox" id="err">只看语义失真</label><button>重置</button><b id="qty"></b></nav>''')
    for j in range(0,120,6):
        a=rs[j]
        parts.append(f'<article data-title="{esc(a["title"])}"><small>{a["i"]:02}　{esc(a["title"])} · 原文</small><h2>{esc(a["a"])}</h2>')
        for r in rs[j:j+6]:
            f,v,s,readable,fmt=r['pts']
            flag='语义不合格 · ' if r['bad'] else ''
            mark='bad' if r['bad'] else ''
            g=r['g']
            parts.append(f'''<div class="row {mark}" data-model="{g//3}" data-cond="{g%3}">
            <header><b>{LABELS[g]}</b><strong>{flag}{r['value']} 分</strong></header>
            <p>{esc(r['b'])}</p><div class="parts">原意 {f}　用词 {v}　句法 {s}　易读 {readable}　格式 {fmt}　｜　初中词　{esc(tags(r))}</div>
            <div class="note">{esc(r['note'])}</div></div>''')
        parts.append('</article>')
    parts.append('''<script>
    const $=id=>document.getElementById(id), fields=['model','cond','case'].map($);
    function show(){let count=0;
    for(const block of document.querySelectorAll('article')){let num=0;
      for(const row of block.querySelectorAll('.row')){
       row.hidden=fields.slice(0,2).some(f=>f.value&&f.value!==row.dataset[f.id])||($('err').checked&&!row.classList.contains('bad'));
       if(!row.hidden)num++;
      }
      block.hidden=!num||!!$('case').value&&$('case').value!==block.dataset.title;
      if(!block.hidden)count+=num
    }$('qty').innerText=count?count+' 条':'无符合条件的结果'}
    for(const f of [...fields,$('err')])f.onchange=show;
    document.querySelector('button').onclick=()=>{for(const f of fields)f.value='';$('err').checked=false;show()};show()</script></body></html>''')
    DEST.write_text(''.join(parts),encoding='utf8')
def verify(rs):
    with CSV.open(encoding='utf-8-sig') as f:
        out=list(csv.DictReader(f))
        assert len(out)==120 and all(x['实际输出']==r['b'] and int(x['最终得分'])==r['value'] for x,r in zip(out,rs))
    assert [round(x[0],2) for x in aggregate(rs)]==[89.65,89.30,93.85,90,89.85,93.55]
    assert sum(r['bad'] for r in rs)==7
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(offline=True)
        page.goto(DEST.as_uri())
        for width in [360,1080]:
            page.set_viewport_size(dict(width=width,height=860))
            page.reload()
            assert page.locator('.row:visible p').all_text_contents()==[r['b'] for r in rs]
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.check('#err')
            assert page.locator('.row:visible').count()==7
            page.select_option('#model','1')
            page.select_option('#cond','2')
            assert page.locator('.row:visible').count()==0
            page.uncheck('#err')
            assert page.locator('.row:visible').count()==20
            page.select_option('#case','轮渡')
            assert page.locator('.row:visible').count()==2
            assert '重新开船' in page.locator('.row:visible').last.inner_text()
            page.click('button')
            assert page.locator('.row:visible').count()==120
            print('Chrome',width,'OK')
        b.close()
if __name__=='__main__':
    lib,rs=dataset()
    render(lib,rs)
    verify(rs)
