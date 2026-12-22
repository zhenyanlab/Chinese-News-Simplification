"""从验收过的训练、验证、测试导出与适配器元数据生成离线对照。"""
from html import escape as e
import csv,json
from backend.core import validate
from backend.process_format import ROOT,sha,parse
from backend.cycle_data import verify
from tests.test_cycle import release
from tests.process_inputs import CASES,NAMES,ARTICLES
from playwright.sync_api import sync_playwright
OUT=ROOT/'output'
DEST=OUT/'cycle-v2.html'
NOTES={
  1:'新版标出了地名“南山”，并去掉主语后多余的逗号。',
  4:'新版补写了“嘴里没有吃的”，还把后一句的“单薄”挪到本句。结合上句，应理解为“用来买衣服、买吃的”。',
  5:'两个版本都改成了第一人称。原诗在描写老翁，“可怜他穿得这么单薄，却怕炭卖不上价，还盼着天再冷些”更贴切。',
  7:'新版改成“人们歇脚休息”，丢失了老翁和牛这两个具体对象。',
  9:'新版仍然使用“黄衣使者”和“白衫儿”，没有解释两个来人的身份和装束。',
  10:'“回车”指调转车头。新版写成“车夫回头呵斥牛”，旧版写成“让人把车推回去”，两者都有偏差。',
  11:'两版都弄错了舍不得炭的人。旧版写成“百姓”，新版写成“宫使舍不得”。应是卖炭老人舍不得这车炭，却无可奈何。',
  14:'新版保留了诗人误以为地上有霜的意思，旧版把误认改成了比喻。',
  20:'两版都保留了“可能”，旧版“装好”比新版“安装完毕”更口语化。',
  29:'新版正确标出了地名“东岛”，也保留了只在上午停靠的限制。',
  32:'旧版误标了“老[人]”，新版把老人写成“老父亲”。两版都有问题。'
}

HEAD="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>中文简化 · 第 2 版训练与盲测对照</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px 14px 64px;max-width:990px;background:#f6f7f5;color:#162d39;font:16px/1.65 system-ui,"Microsoft Yahei",sans-serif}
h1{font-size:clamp(23px,4vw,34px);margin:6px 0}h2{font-size:19px}p{margin:8px 0}
small,summary,a{color:#326760}section,article{background:white;border:1px solid #cedbd6;border-radius:12px;padding:16px;margin:14px 0}
nav{position:sticky;top:0;background:#f6f7f5ed;display:flex;align-items:center;flex-wrap:wrap;gap:6px;padding:10px 0}
select,button{background:white;border:1px solid #b7cec6;border-radius:7px;padding:8px;max-width:100%;font:inherit;color:inherit}summary,button{cursor:pointer}
#kind{background:#14584e;color:white}table{border-collapse:collapse;width:100%;font-size:15px;text-align:center;font-variant-numeric:tabular-nums}
td,th{padding:6px 1px;border-bottom:1px solid #d8e2db}tr.best{background:#e3f6ed;color:#15594c;font-weight:700}
article{padding:0;overflow:hidden}header{padding:12px 16px;background:#eef3f1;color:#425b57}
.row{border-top:1px solid #e7ece9;padding:11px 16px}.name{font-size:14px;font-weight:650;color:#4e676f}.row:last-child{background:#f3fbf8}.row:last-child .name{color:#00735e}.content{display:block;width:100%;font-size:19px;overflow-wrap:anywhere;white-space:pre-wrap;line-height:1.75;margin:3px 0}
details{padding:8px 16px}details p{white-space:pre-line}#count{margin-left:auto}a{overflow-wrap:anywhere}
@media(max-width:520px){body{padding:12px 8px}section{padding:10px}select,button{font-size:14px}nav{position:static}.row{padding:10px}.content{font-size:18px}}
</style><body><small>中文简化实验　/　Qwen3.5-4B　/　V2</small>
<h1>五轮输出蒸馏与逐句对照</h1>
<p>DeepSeek Flash 提供改写答案。Qwen3.5-4B 以 4 位 QLoRA 连续训练，每轮用 100 条新句对，完成后用相同的 20 条验证。下方可查看独立测试和全部语料。</p>"""

SCRIPT="""<script>
const $=x=>document.getElementById(x),all=[...document.querySelectorAll('article')],kind=$('kind'),topic=$('topic'),turn=$('turn');
function filter(){
let n=0;
for(const x of all){const d=x.dataset;x.hidden=d.split!==kind.value||!!topic.value&&d.title!==topic.value||!!turn.value&&turn.value!==d.turn;if(!x.hidden)n++}
$('count').textContent=n+' 条';
}
function change(){
turn.hidden=kind.value!=='train';turn.value='';
topic.replaceChildren(new Option('全部篇目',''));
for(const t of new Set(all.filter(x=>x.dataset.split===kind.value).map(x=>x.dataset.title)))topic.add(new Option(t,t));
filter();
}
kind.onchange=change;topic.onchange=filter;turn.onchange=filter;
$('reset').onclick=()=>{kind.value='test';change()};change()
</script></body></html>"""

def row(name,content):
    return f'<div class="row"><div class="name">{e(name)}</div><div class="content">{e(content)}</div></div>'

def read(file):
    with (OUT/(file+'.csv')).open(encoding='utf8',newline='') as f:return list(csv.reader(f))

def render():
    data=release()
    verify(data)
    meta=json.loads((ROOT/'weights/compare-v2-4b-answer/complete.txt').read_text())
    assert sha(data[:20])==meta['experiment']['valid_sha'] and sha(data[20:])==meta['experiment']['answer_sha']
    docs={x['doc']:x for x in data if x['category'] in ('新闻','时事')}
    lens=[len(''.join(x['lines'])) for x in docs.values()]
    chosen=meta['chosen']
    parts=[HEAD,f"""<section><b>第 {chosen} 轮的验证损失最低</b>
    <p>未训练时为 {meta['initial']:.4f}。数值越低，代表对教师答案的预测越接近。它不能直接衡量事实是否准确。</p>
    <table><thead><tr><th>轮次</th><th>累计训练</th><th>训练损失</th><th>验证损失</th></tr></thead><tbody>"""]
    for i,(t,v) in enumerate(meta['epochs'],1):
        best='best' if i==chosen else ''
        parts.append(f'<tr class="{best}"><td>{i}</td><td>{100*i}</td><td>{t:.4f}</td><td>{v:.4f}</td></tr>')
    parts.append(f"""</tbody></table>
    <p>每轮包括 15 条时事、37 条模拟新闻、42 条古诗、6 条文言文。短讯每篇 {min(lens)}–{max(lens)} 字，含标点，不计换行。时事稿根据公开材料重新编写，可查看来源。模拟新闻为虚构情境。</p>
    <p>80 篇用于训练，另 4 篇用于验证。独立测试沿用 36 条原题，未参与训练或选轮。V1 为工作台原版，V2 是单独保存的新适配器。最佳权重实际训练了 400 条。</p>
    <p>本次复测对 C、E、F 统一使用纯正文提示。三组权重保持原样，108 条原始回复均未带格式标签。基模有 2 条多行输出，按原样保留。训练损失沿用原训练记录。</p>
    <p><b>建议保留 V1。</b> V2 的 36 条回答均符合输出格式，但测试第 4、11 句出现明显语义错误。第 11 句把舍不得炭的人写成了宫使，常规数字和括号检查未能发现。下方抽查意见与模型输出分开显示，不作为准确率统计。</p>
    <small>远端 RTX 5070　·　训练计时 {meta['seconds']} 秒　·　显存分配峰值 {meta['peak_mib']} MiB</small></section>
    <nav><select id="kind" aria-label="集合"><option value="test">独立测试 · 36</option><option value="valid">固定验证 · 20</option><option value="train">新增训练 · 500</option></select>
    <select id="topic" aria-label="篇目"></select><select id="turn" aria-label="轮次"><option value="">全部轮次</option>{''.join(f'<option value="{i}">第 {i} 轮</option>' for i in range(1,6))}</select><button id="reset">重置</button><b id="count"></b></nav>""")
    for j,((a,i),b,c,v1,v2) in enumerate(zip(CASES,read('bench-teacher')+read('process-teacher'),read('plain-base'),read('plain-v1'),read('plain-v2'),strict=True),1):
        assert b[0]==c[0]==v1[0]==v2[0]==a[i] and v2[2]==parse(v2[1])[0]
        title=e(NAMES[ARTICLES.index(a)])
        parts.append(f'<article data-split="test" data-title="{title}"><header>测试 {j}　·　{title}　第 {i+1} 句</header>')
        for label,s in [('A　原文',a[i]),('B　DeepSeek Flash 教师',b[1]),('C　Qwen3.5-4B 原始基模',c[2]),('E　Qwen3.5-4B 输出蒸馏 V1 · 73 条',v1[2]),('F　Qwen3.5-4B 输出蒸馏 V2 · 第 %d 轮'%chosen,v2[2])]:
            parts.append(row(label,s))
        assert v2[4]=='仅改写'
        notes=[]
        for label,record in [('C',c),('E',v1),('F',v2)]:
            assert record[1]==record[2]
            assert tuple(record[2:])==parse(record[1])
            assert '改写：' not in record[2] and '改写:' not in record[2]
            if record[4]!='仅改写':notes.append(label+' 格式提示 · 回复分成多行，请检查是否混入邻句。')
        for k,output in [('V1',v1[2]),('V2',v2[2])]:
            for issue in validate(a[i],output,[]):
                notes.append(k+' 规则提示 · '+issue+'（检查方括号中的名字是否出现在本句）')
        if j in NOTES:notes.append('抽查 · '+NOTES[j])
        for note in notes:parts.append('<header style="background:#fff4da;color:#674213">'+e(note)+'</header>')
        parts.append('</article>')
    for x in sorted(data,key=lambda r:(r['category'],r['title'],r['sentence'])):
        t=x['round']
        part='train' if t else 'valid'
        name=f'第 {t} 轮' if t else '固定验证'
        title=e(x['title'])
        src=e(x['source'])
        if src.startswith('https://'):src=f'<a href="{src}" target="_blank" rel="noopener noreferrer">时事稿的公开来源</a>'
        parts.append(f"""<article data-split="{part}" data-turn="{t}" data-title="{title}"><header>{name} · 样本 {x['position']}　/　{e(x['category'])} · {title}　第 {x['sentence']} 句</header>""")
        parts.extend((row('A　原文',x['original']),row('B　DeepSeek Flash 教师答案',x['answer'])))
        full=e('\n'.join(x['lines']))
        parts.append(f'<details><summary>查看整篇原文与出处</summary>{src}<p>{full}</p></details></article>')
    DEST.write_text(''.join(parts)+SCRIPT,encoding='utf8')

def check():
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(offline=True)
        page.goto(DEST.as_uri())
        for width in [320,980]:
            page.set_viewport_size(dict(width=width,height=900))
            page.reload()
            for kind,n in [('test',36),('valid',20),('train',500)]:
                page.select_option('#kind',kind)
                assert page.locator('article:visible').count()==n
                assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                    [...document.querySelectorAll('article:not([hidden]) .content')].every(x=>x.offsetWidth>innerWidth*.7 && x.getBoundingClientRect().top>=x.previousElementSibling.getBoundingClientRect().bottom-1)""")
            for t in range(1,6):
                page.select_option('#turn',str(t))
                assert page.locator('article:visible').count()==100
            page.select_option('#turn','')
            page.select_option('#topic','铁路客货运情况')
            page.locator('article:visible summary').first.click()
            assert '铁路' in page.locator('article:visible details p').first.inner_text()
            page.click('#reset')
            page.select_option('#topic','卖炭翁')
            assert page.locator('article:visible').count()==12
            assert '宫使舍不得' in page.locator('article:visible').nth(10).inner_text()
            assert page.locator('article:visible').first.locator('.content').nth(2).inner_text()=='卖炭翁，在南山里砍柴烧炭。'
            print('Chrome',width,'OK')
        b.close()

if __name__=='__main__':
    render()
    check()
