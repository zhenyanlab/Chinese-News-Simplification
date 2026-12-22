"""把评测导出合并为离线逐句报告。所有可见回答均直接来自模型。"""
from pathlib import Path
import csv,json,hashlib,html,sys
from tests.fixtures import ITEMS,TITLES,TEST
from backend.fetch_qlora import REVS
from backend.lessons import TRAIN,VALID

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output'
REPORT=OUT/'qwen-4b-8b-comparison.html'
LABELS=[
    ('原文',''),
    ('DeepSeek Flash','教师模型'),
    ('Qwen3.5-4B','原始基模 · 未微调'),
    ('Qwen3.5-4B','手写样例微调'),
    ('Qwen3.5-4B','DeepSeek Flash 输出蒸馏'),
    ('Qwen3-8B','原始基模 · 未微调'),
    ('Qwen3-8B','手写样例微调'),
    ('Qwen3-8B','DeepSeek Flash 输出蒸馏')]
LETTERS='ABCDEFGH'
esc=html.escape

def source():
    ref=[a[i] for a,i in ITEMS]
    assert len(ref)==22 and all(s not in TRAIN+VALID for s in ref)
    def read(tag):
        with (OUT/f'bench-{tag}.csv').open(encoding='utf8',newline='') as f:
            rows=list(csv.reader(f))
        assert [row[0] for row in rows]==ref
        assert all(len(row)==(3 if tag=='teacher' else 4) for row in rows)
        return rows
    all_rows=[]
    for teacher,four,eight in zip(read('teacher'),read('4b'),read('8b'),strict=True):
        cols=[teacher[0],teacher[1],*four[1:],*eight[1:]]
        assert len(cols)==len(LABELS) and all(v.strip() for v in cols)
        all_rows.append((cols,teacher[2]))
    return all_rows

def training():
    stats=[]
    for size in ['4b','8b']:
        for kind in ['manual','flash']:
            d=ROOT/'weights'/f'{kind}-nf4-{size}'
            m=json.loads((d/'complete.txt').read_text())
            assert m['model']==REVS[size][0] and m['train']==73 and m['valid']==6
            assert m['epochs'][m['chosen']-1][1]==min(t[1] for t in m['epochs'])
            assert (d/'adapter_model.safetensors').stat().st_size>10000
            stats.append(m)
    assert len({x['source_sha'] for x in stats})==1
    assert stats[0]['train_sha']==stats[2]['train_sha']!=stats[1]['train_sha']==stats[3]['train_sha']
    return stats

STYLE="""
:root{color:#1e2d37;background:#f4f5f2;font:16px/1.65 "Microsoft YaHei UI","PingFang SC",sans-serif}
*{box-sizing:border-box}body{margin:0}main{width:min(1080px,96%);margin:28px auto 72px}
header{padding:6px 6px 16px}.eyebrow{font-weight:650;color:#056455;font-size:14px;letter-spacing:.04em}
h1{font-size:clamp(23px,3.6vw,35px);line-height:1.35;margin:8px 0;letter-spacing:-.02em}
p{margin:0}.sub,summary,small,.tip{color:#50616c;font-size:14px}summary{cursor:pointer;font-weight:600;padding-block:9px}
nav{background:#f4f5f2;position:sticky;top:0;z-index:1;display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:12px 4px;border-block:1px solid #d4dfd9}
select,button{font:inherit;color:inherit;background:white;padding:6px 10px;border:1px solid #b7c6c2;border-radius:7px;cursor:pointer}
output{color:#37594f;margin-left:auto;font-size:14px}
article{background:white;border:1px solid #dce3df;border-radius:12px;margin:20px 0;overflow:hidden}
h2{display:flex;align-items:center;gap:10px;margin:0;padding:10px 20px;background:#203e43;color:white;font-size:16px}
h2 small{color:#d7e9e6;font-weight:400;margin-left:auto}
.row{display:grid;grid-template-columns:46px minmax(0,1fr);align-items:baseline;gap:5px 10px;padding:12px 20px;border-top:1px solid #e5ebe9}
.num{font:650 14px/1.75 Consolas,monospace;text-align:center;border-radius:5px;background:#eaf0f0}
.name{font-size:15px;font-weight:650}.method{display:inline-block;margin-left:10px;font-size:13px;font-weight:500;color:#596875}
.row>div:last-child{grid-column:1/-1;min-width:0;width:100%}.name{min-width:0;overflow-wrap:anywhere}.content{font-size:17px;line-height:1.78;overflow-wrap:anywhere;white-space:pre-wrap}
.A{background:#f6f8f6}.A .content{font-weight:650;font-size:18px}
.B{background:#eff9f5}.B .num{background:#d0ede3;color:#035e4c}.B .name{color:#075b4b}
.C .num,.D .num,.E .num{background:#e4edfe;color:#24508c}
.F .num,.G .num,.H .num{background:#eee8ff;color:#51318c}
.C,.F{border-top:2px solid #c9d6d5}.warn{color:#963915;font-size:14px}
[hidden]{display:none!important}table{border-collapse:collapse;min-width:610px;font-size:14px}th,td{padding:7px 12px;text-align:left;border-bottom:1px solid #cad7d4}
.scroll{overflow:auto;margin:8px 0}
@media(max-width:790px){main{width:96%;margin-top:14px}.row{grid-template-columns:40px 1fr;padding:11px 14px;gap:5px 10px}.content{font-size:16px}.method{display:inline;margin-left:7px}.name{font-size:14px}h2{padding-inline:14px}nav{gap:6px}select,button{font-size:14px;padding:6px}output{font-size:13px;margin-left:0}nav label{font-size:0}}
@media print{nav,details{display:none}main{width:100%;margin:0}article,.row{break-inside:avoid}h2{background:white;color:black}h2 small{color:#345}.row{padding:6px}.content{font-size:11pt}}
"""
SCRIPT="""
const group=document.getElementById('group'), view=document.getElementById('view');
function filter(){
 let count=0;
 for(const a of document.querySelectorAll('article')){
   a.hidden=!!group.value && group.value!==a.dataset.group;
   if(!a.hidden)count++;
   for(const r of a.querySelectorAll('.row'))r.hidden=!view.value.includes(r.dataset.key);
 }
 document.querySelector('output').textContent=count+' 组 · 每组 '+view.value.length+' 行';
}
for(const s of [group,view])s.onchange=()=>{filter();window.scrollTo(0,0)};
document.querySelector('button').onclick=()=>{group.selectedIndex=0;view.selectedIndex=0;filter();window.scrollTo(0,0)};
filter();
"""

def write():
    rows=source()
    stats=training()
    options=''.join(f'<option value="{i}">{title}（{len(TEST[i])}）</option>' for i,title in enumerate(TITLES))
    scores=''
    for i,m in enumerate(stats):
        epoch=m['chosen']
        scores+=f"<tr><td>{m['model']}</td><td>{'手写样例微调' if i%2==0 else 'DeepSeek Flash 输出蒸馏'}</td><td>{epoch}</td><td>{m['peak_mib']/1024:.2f} GiB</td><td>{m['initial']:.3f} → {m['epochs'][epoch-1][1]:.3f}</td></tr>"
    parts=[f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>中文简化逐句对照 · DeepSeek Flash / Qwen3.5-4B / Qwen3-8B</title><style>{STYLE}</style></head>
<body><main><header><div class="eyebrow">中文简化　/　古诗与新闻　·　22 组留出样本</div>
<h1>原文、DeepSeek Flash 与两款 Qwen 逐句对照</h1>
<p class="sub">A 原文　 B DeepSeek Flash　 C–E Qwen3.5-4B　 F–H Qwen3-8B</p>
<p class="sub">每款 Qwen 依次展示未微调、手写样例微调、DeepSeek Flash 输出蒸馏。字母代表版本，数字代表原句序号。默认只显示 A、B、E。</p>
<details><summary>训练方式与显存实测</summary>
<p class="tip">Qwen3-8B 指 Qwen3 的 80 亿参数版本。两款模型均用 4 位 NF4 加载，关闭思考模式。每款模型各训练两份独立的 QLoRA 适配器，秩为 8。两组使用相同的 73 条原句，“手写样例微调”组学习由助手预先编写的示范答案，蒸馏组学习 DeepSeek Flash 生成并通过检查的答案。蒸馏只使用最终文本。</p>
<div class="scroll"><table><thead><tr><th>模型</th><th>训练方式</th><th>保留轮次</th><th>显存峰值</th><th>验证损失</th></tr></thead><tbody>{scores}</tbody></table></div>
<p class="tip">RTX 5070 12 GB，显存按 PyTorch 峰值分配统计。每次训练 2 轮，按 6 句手写验证答案的平均损失选择一轮。结果可能偏向同风格答案，只用于选轮，不能当作正确率或直接跨模型排名。22 句均未用于本次训练或选轮。Flash 读取整篇并复核，Qwen 仅接收原句与前后各一句。方括号标出模型识别的专名。</p></details>
</header><nav><label>篇目 <select aria-label="选择篇目" id="group"><option value="">全部篇目</option>{options}</select></label>
<label>比较 <select aria-label="比较范围" id="view"><option value="ABE">原文 + Flash + 4B 输出蒸馏</option><option value="ABCDEFGH">全部模型和训练方式</option><option value="ABEH">两款蒸馏模型</option><option value="ABDG">两款手写微调模型</option><option value="ABCF">两款未微调模型</option><option value="ABCDE">Qwen3.5-4B 全部版本</option><option value="ABFGH">Qwen3-8B 全部版本</option><option value="ABH">只看 Qwen3-8B 蒸馏版</option></select></label>
<button type="button">重置</button><output></output></nav>"""]
    k=0
    for group,article in enumerate(TEST):
        for i in range(len(article)):
            texts,issues=rows[k]
            k+=1
            parts.append(f'<article data-group="{group}"><h2>{TITLES[group]}<small>第 {i+1} / {len(article)} 句　·　总序号 {k:02}</small></h2>')
            for key,(label,kind),text in zip(LETTERS,LABELS,texts,strict=True):
                warning=f'<div class="warn">待复核　{esc(issues)}</div>' if key=='B' and issues else ''
                parts.append(f'<div class="row {key}" data-key="{key}"><div class="num">{key}{k}</div><div class="name">{label}<small class="method">{kind}</small></div><div><p class="content">{esc(text)}</p>{warning}</div></div>')
            parts.append('</article>')
    parts.append(f'</main><script>{SCRIPT}</script></body></html>')
    REPORT.write_text('\n'.join(parts),encoding='utf8')

def verify():
    from playwright.sync_api import sync_playwright
    rows=source()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page(offline=True)
        page.goto(REPORT.as_uri())
        for width in (1200,390):
            page.set_viewport_size({'width':width,'height':840})
            page.reload()
            assert page.locator('article').count()==22
            assert page.locator('.num:visible').all_text_contents()==[k+str(n) for n in range(1,23) for k in 'ABE']
            page.locator('#view').select_option('ABCDEFGH')
            assert page.locator('.content').all_text_contents()==[t for cols,_ in rows for t in cols]
            assert page.locator('.num').all_text_contents()==[c+str(n) for n in range(1,23) for c in LETTERS]
            assert page.locator('.name').all_text_contents()==[a+b for a,b in LABELS]*22
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert page.evaluate("""[...document.querySelectorAll('article')].every(a=>[...a.querySelectorAll('.row')].every((r,i,l)=>!i||l[i-1].getBoundingClientRect().bottom<=r.getBoundingClientRect().top))""")
            page.locator('#group').select_option('1')
            assert page.locator('article:visible').count()==4
            for keys in ('ABEH','ABDG','ABCF','ABCDE','ABFGH','ABH'):
                page.locator('#view').select_option(keys)
                assert page.locator('.num:visible').all_text_contents()==[k+str(n) for n in range(13,17) for k in keys]
            page.locator('button').click()
            assert page.locator('.content:visible').count()==66
            page.locator('#view').select_option('ABCDEFGH')
            page.locator('summary').click()
            assert page.locator('tbody tr:visible').count()==4
            print('offline OK',width)
        from tests.row_layout import check
        check(page)
        if '--preview' in sys.argv:
            page.set_viewport_size({'width':760,'height':1000})
            page.reload()
            page.screenshot(path=str(ROOT/'tmp/comparison-preview.png'))
        browser.close()
    print(hashlib.sha256(REPORT.read_bytes()).hexdigest())
if __name__=='__main__':
    write()
    verify()
