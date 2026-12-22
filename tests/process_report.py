"""v1.0 默认四行报告。只读固定的模型评测导出。"""
import csv,hashlib,json
from html import escape as esc
from tests.process_inputs import ARTICLES,NAMES,CASES
from tests.model_report import STYLE
from tests.row_layout import check
from backend.process_format import ROOT,folder,parse
from tests.sentence_diff import diff,measure,pct
from tests.pdf_web import highlight,snapshot,WEB_CSS,SCRIPT
from playwright.sync_api import sync_playwright
OUT=ROOT/'output'
REPORT=OUT/'distillation-comparison.html'
labels={'A':('原文',''),'B':('DeepSeek Flash','教师模型'),
        'C':('Qwen3.5-4B','原始基模 · 未微调'),
        'E':('Qwen3.5-4B','输出蒸馏 · 只学答案')}
def read(stem):
    with (OUT/(stem+'.csv')).open(encoding='utf8',newline='') as f:return list(csv.reader(f))

def dataset():
    meta=json.loads((folder()/'complete.txt').read_text())
    assert meta['experiment']['mode']=='answer' and meta['chosen']==2
    rows=[]
    for (a,i),teacher,base,answer in zip(CASES,read('bench-teacher')+read('process-teacher'),
                read('plain-base'),read('plain-v1'),strict=True):
        assert a[i]==teacher[0]==base[0]==answer[0] and not teacher[2]
        assert parse(answer[1])==(answer[2],'','仅改写')
        rows.append(dict(A=a[i],B=teacher[1],C=base[2],E=answer[2]))
    assert len(rows)==36 and all(t.strip() for row in rows for t in row.values())
    return rows

def scores(rows):
    # 复用已验收的纯文本导出，离线重建时仍只读，不需要启动工作台数据库。
    words=(OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines()
    if len(set(words))!=11677 or '完毕' not in words or '尚未' in words:
        raise ValueError('小学词库不完整')
    lib=dict.fromkeys(words,(1,))
    results=[]
    for row in rows:
        group={}
        for k in 'BCE':
            m=measure(row[k],lib)
            change=pct(*diff(row['A'],row[k]))
            group[k]=(f'用词 {m["cover"]:.1f} 分',
                      f'与原文差异 {change:.1f}%　·　小学词 {m["inside"]}/{m["total"]}　·　词库外 {100-m["cover"]:.1f}%')
        results.append(group)
    return results

def sections(rows):
    lib=set((OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines())
    ratings=scores(rows)
    parts=[]
    credits={'卖炭翁':' · 白居易','静夜思':' · 李白','蚕妇':' · 张俞'}
    n=0
    for g,article in enumerate(ARTICLES):
        for i in range(len(article)):
            texts=rows[n]
            n+=1
            parts.append(f'<article data-group="{g}"><h2>{NAMES[g]}{credits.get(NAMES[g],'')}<small>第 {i+1} / {len(article)} 句　·　总序号 {n:02}</small></h2>')
            for key,(label,method) in labels.items():
                badge=detail=''
                if key!='A':
                    score,info=ratings[n-1][key]
                    badge=f'<span class="score">{score}</span>'
                    detail=f'<small class="metric">{info}</small>'
                parts.append(f'<div class="row {key}"><div class="num">{key}{n}</div><div class="name">{label}<small class="method">{method}</small></div>{badge}<div><p class="content">{highlight(texts[key],lib)}</p>{detail}</div></div>')
            parts.append('</article>')
    return ''.join(parts)

def render(rows):
    options=''.join(f'<option value="{i}">{title}（{len(a)}）</option>' for i,(a,title) in enumerate(zip(ARTICLES,NAMES)))
    parts=[f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>中文简化逐句对照 · Qwen3.5-4B</title><style>{STYLE}
.E .num{{background:#eeebfc;color:#5537a0}}.E{{border-top:1px solid #ded8ed}}
.row:not(.A){{grid-template-columns:46px minmax(0,1fr) auto}}
.score{{color:#175b51;font-size:14px;font-weight:650;white-space:nowrap;font-variant-numeric:tabular-nums}}
.metric{{display:block;margin-top:5px;color:#48685e;font-size:13px;font-variant-numeric:tabular-nums;text-wrap:pretty}}
@media(max-width:790px){{.row:not(.A){{grid-template-columns:40px minmax(0,1fr) auto}}.score{{font-size:13px}}.method{{display:block;margin-left:0}}}}
{WEB_CSS}</style></head><body><main><header><div class="eyebrow">中文简化　/　版本 1.0　·　36 组逐句对照</div>
<h1>Qwen3.5-4B 蒸馏前后逐句对照</h1>
<p>A 原文　 B DeepSeek Flash　 C Qwen3.5-4B 未微调　 E Qwen3.5-4B 输出蒸馏</p>
<div class="tools"><select id="edition" aria-label="报告版本"><option value="pdf">PDF 原版</option><option value="latest">纯正文复测版</option></select><a href="#architecture" id="jump">架构与方法 ↓</a><a href="pdf/chinese-simplification-v1.0.pdf" target="_blank">查看原 PDF ↗</a></div>
<p class="tip"><mark>黄色</mark> 表示小学词库外的词，含初中词和未收录词。专名和古诗文可能被分错。<span id="version"></span></p>
<details><summary>训练与对照方法</summary>
<p class="tip">用词分按小学一至六年级词库覆盖率计算，满分 100。原文差异度用去掉标点和空格后的字符编辑距离除以较长句的长度。分词可能有偏差，古诗和专名尤其如此。分数不代表语义准确度。</p>
<p class="tip">C、E 使用同一份 4 位 NF4 基模、相同的提示和解码设置。两者都只读当前句及相邻原句。C 不加载适配器。E 使用 73 条 DeepSeek Flash 最终答案，经过两轮 QLoRA 训练，展示提取出的改写正文。B 读取全文并进行复核。以上 36 句均未参与本轮微调。</p></details>
</header><nav><label>篇目 <select aria-label="选择篇目" id="group"><option value="">全部篇目</option>{options}</select></label>
<input type="search" id="search" aria-label="搜索正文或编号" placeholder="搜索正文或编号"><button id="reset">重置</button><output>36 组 · 每组 4 行</output></nav>"""]
    pdf,appendix=snapshot(rows,read)
    parts.extend(['<div id="list">',sections(pdf),'</div><template id="newer">',sections(rows),
                 '</template><section id="architecture"><small>PDF 第 19 页　/　附录</small>',appendix,
                 '<a id="back" href="#">返回逐句对照 ↑</a></section></main><script>',SCRIPT,'</script></body></html>'])
    REPORT.write_text('\n'.join(parts),encoding='utf8')

def verify(rows):
    pdf,_=snapshot(rows,read)
    expected=[scoreset[k] for scoreset in scores(pdf) for k in 'BCE']
    lib=(OUT/'primary-1-6.txt').read_text(encoding='utf8').splitlines()
    index=dict.fromkeys(lib,(1,))
    def check_terms(page,data):
        actual=page.locator('.content').evaluate_all("""ps=>ps.map(p=>[p.textContent,[...p.querySelectorAll('mark')].map(m=>[m.textContent,getComputedStyle(m).backgroundColor])])""")
        assert len(actual)==144
        for (s,marks),text in zip(actual,[r[k] for r in data for k in 'ABCE'],strict=True):
            assert s==text
            assert [m[0] for m in marks]==measure(s,index)['unknown'],(s,marks)
            assert all(m[1]=='rgb(255, 227, 103)' for m in marks)
        assert page.locator('.A .score,.A .metric').count()==0
        assert page.locator('.metric:visible').count()==108
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(offline=True)
        page.goto(REPORT.as_uri())
        for width in (1200,390):
            page.set_viewport_size(dict(width=width,height=860))
            page.reload()
            visible=page.locator('.content:visible')
            check_terms(page,pdf)
            assert page.locator('.name').all_text_contents()==[a+b for a,b in labels.values()]*36
            assert page.locator('.num').all_text_contents()==[k+str(i) for i in range(1,37) for k in 'ABCE']
            assert page.locator('.A .score,.A .metric').count()==0
            assert page.locator('.score:visible').all_text_contents()==[v[0] for v in expected]
            assert page.locator('.metric:visible').all_text_contents()==[v[1] for v in expected]
            assert not page.locator('button.score,.metric[hidden]').count()
            assert page.locator('.metric').evaluate_all('(nodes)=>nodes.every(n=>n.getBoundingClientRect().top>=n.previousElementSibling.getBoundingClientRect().bottom-1)')
            assert not page.locator('.P,#include,#outcome').count()
            page.locator('#group').select_option('0')
            assert visible.count()==48
            assert page.locator('.score:visible').count()==36
            assert page.locator('.metric:visible').count()==36
            page.locator('#reset').click()
            assert page.locator('.metric:visible').count()==108
            assert visible.count()==144
            page.fill('#search','炭车')
            assert 0<visible.count()<144
            page.click('#reset')
            page.click('#jump')
            assert page.evaluate("document.querySelector('#architecture').getBoundingClientRect().top < innerHeight")
            page.click('#back')
            page.select_option('#edition','latest')
            page.wait_for_function("document.querySelector('#version').textContent.includes('复测版')")
            check_terms(page,rows)
            assert page.locator('.C .content:visible').all_text_contents()==[r[2] for r in read('plain-base')]
            page.select_option('#edition','pdf')
            page.wait_for_function("document.querySelector('#version').textContent.includes('原版')")
            assert '每组 4 行' in page.locator('output').inner_text()
        check(page)
        page.set_viewport_size(dict(width=900,height=850))
        page.screenshot(path=str(ROOT/"tmp/pdfs/web-review.png"))
        b.close()
    print('PASS offline comparison',hashlib.sha256(REPORT.read_bytes()).hexdigest())
if __name__=='__main__':
    rows=dataset()
    render(rows)
    verify(rows)
