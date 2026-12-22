"""Read the offline v1.0 HTML, print two full groups per page and a one-page architecture note."""
from pathlib import Path
import hashlib,re,sys
from tests.process_report import OUT,REPORT,ROOT,dataset
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(ROOT/'tmp/pdfs/lib'))
from pypdf import PdfReader

PDF=OUT/'pdf'/'chinese-simplification-v1.0.pdf'
STYLE="""
@page { size:210mm 297mm;margin:0 }
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
html,body{background:white;color:#193039;font-family:"Microsoft YaHei","Microsoft YaHei UI",sans-serif;margin:0;padding:0;font-size:11pt}
.sheet{height:296.4mm;width:210mm;break-after:page;padding:12mm 15mm 10mm;display:flex;flex-direction:column;}
.sheet:last-child{break-after:auto}
.head,.foot,.top,.line{display:flex;justify-content:space-between;align-items:center}
.head{padding-bottom:3.5mm;border-bottom:2px solid #17685f;letter-spacing:.05em;color:#195e57;font-size:9.5pt;font-weight:700}
.head span+span{color:#4c6672;font-weight:500;letter-spacing:.015em}
.foot{color:#51656c;line-height:1.45;border-top:1px solid #c1d2d0;padding-top:3mm;font-size:8.5pt;margin-top:auto}
.foot b{font-family:Arial,sans-serif;color:#165852;letter-spacing:.08em}
.pagebody{height:247mm;display:flex;flex-direction:column;gap:6mm;margin:5mm 0}
article{display:flex;flex-direction:column;min-height:max-content;flex:1;margin:0;border:1px solid #d0dedb;border-radius:7px;overflow:hidden}
.top{color:white;background:#193f45;padding:2.2mm 4mm;font-size:12pt;font-weight:650;line-height:1.4}
.top span+span{font-size:9pt;font-weight:400;color:#e1eeeb}
.row{flex:1;min-height:max-content;display:flex;flex-direction:column;justify-content:center;gap:1mm;padding:2.15mm 4mm;border-top:1px solid #dfe8e6}
.line{justify-content:flex-start;gap:2.8mm;line-height:1.35;font-size:9pt;font-weight:600;color:#365362}
.num{display:block;font:700 9.5pt/1.65 Consolas,monospace;min-width:10mm;text-align:center;background:#e4ecee;border-radius:4px;}
.name small{font-size:8.5pt;border-left:1px solid #b8c9c8;padding-left:2mm;margin-left:2mm;color:#455e67;font-weight:400}
.content{font-size:11.3pt;line-height:1.52;white-space:pre-wrap;margin:0;overflow-wrap:anywhere;letter-spacing:.01em}
.A{background:#f2f6f5}.A .content{font-weight:600}
.B .num{color:#055a47;background:#d4f3e9}.B .name{color:#075e4b}
.C .num{background:#e1ebff;color:#174e8e}.C .name{color:#204d86}
.E .num{background:#e8e4fe;color:#48328c}.E .name{color:#48328c}
.compact .row{padding-block:1.6mm;gap:.65mm}
.compact .content{line-height:1.45;font-size:10.8pt}
.tight .content{line-height:1.4;font-size:10.25pt}
.tight .row{padding-block:1.2mm;gap:.55mm}
h1{font-size:22pt;line-height:1.4;margin:7mm 0 2mm}h2{font-size:13pt;margin:5.7mm 0 2mm;color:#135f56}
.note{font-size:10.5pt;line-height:1.7;margin:0 0 2mm}
.flow{display:flex;align-items:center;justify-content:space-between;gap:2mm;background:#eaf5f2;border:1px solid #cfdfdf;border-radius:6px;padding:4mm;font-size:10pt;text-align:center}
.flow b{color:#075e4b}.flow small{display:block;font-size:8.5pt;margin-top:1mm}
.entry{display:grid;grid-template-columns:46mm 1fr;gap:4mm;padding:3mm 1mm;border-bottom:1px solid #d8e0e0;font-size:10.3pt;line-height:1.6}
.entry b{color:#15564c}
"""
APPENDIX="""
<h1>中文简化的输出与架构</h1>
<p class="note">本版收录 36 组古诗、文言文和新闻短句。每组按 A、B、C、E 排列。字母表示来源，数字表示同一条原句的编号。每个模型都可以把一句原文拆成多个短句。</p>
<h2>四行分别怎样生成</h2>
<div class="entry"><b>A　原文</b><span>保留原句顺序。预处理时，原有方括号转成中文双引号，留出方括号供模型标注专名。</span></div>
<div class="entry"><b>B　DeepSeek Flash</b><span>教师模型读取全文，先提取事实，再改写。程序检查数字、单位和专名，模型分别检查原意与可读性。问题句最多重写一次。</span></div>
<div class="entry"><b>C　Qwen3.5-4B 基模</b><span>基模用 NF4 量化，不加载微调权重。使用纯正文提示，仍可能重复或混入相邻句。</span></div>
<div class="entry"><b>E　Qwen3.5-4B 蒸馏版</b><span>基模加载输出蒸馏适配器，展示提取出的改写正文。训练用的是 DeepSeek Flash 生成并通过检查的 73 条最终答案。</span></div>
<h2>工作台如何运行</h2>
<div class="flow"><div><b>React 页面</b><small>输入和对照</small></div>→<div><b>SSH 转发</b><small>本机连接远端</small></div>→<div><b>FastAPI</b><small>分句与调用模型</small></div>→<div><b>MySQL</b><small>保存结果与复核记录</small></div></div>
<p class="note" style="margin-top:3mm">远端后端请求云端 Flash 生成 B。在 RTX 5070 上，程序先生成 C，再加载适配器生成 E。C 和 E 的输入相同，均只读当前原句和前后各一句，不读取 B 的答案。</p>
<h2>怎样看这份对照</h2>
<p class="note">输出蒸馏采用 4 位 QLoRA，训练 2 轮。36 条对照句均未参与这次微调。可先比较 C 和 E 是否保留原意，再参考 B 看表达是否自然。B 也可能出错，不作为唯一标准答案。</p>
<p class="note">本版不使用词库白名单。小学六年级是目标阅读水平，尚未经过小学生实读验证。工作台对 C、E 做规则检查，人工复核状态只针对 B。</p>
"""
def build():
    PDF.parent.mkdir(exist_ok=True)
    rows=dataset()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page(offline=True)
        page.goto(REPORT.as_uri()+'#latest')
        page.emulate_media(media='print')
        assert page.locator('.content').all_text_contents()==[r[k] for r in rows for k in 'ABCE']
        info=page.evaluate("""([css,app])=>{
        const articles=Array.from(document.querySelectorAll('article'));
        document.querySelectorAll('style,script').forEach(e=>e.remove());
        document.body.replaceChildren();document.title='中文简化逐句对照 | Qwen3.5-4B | v1.0';
        let style=document.createElement('style');style.textContent=css;document.head.append(style);
        const report=[];
        for(let n=0;n<19;n++){
          const sheet=document.createElement('section');sheet.className='sheet';document.body.append(sheet);
          let label=n==18?'附录　/　架构与方法':'Qwen3.5-4B　 /　 第 '+(n*2+1)+'、'+(n*2+2)+' 组';
          sheet.innerHTML='<div class="head"><span>中文简化逐句对照　 /　 V1.0</span><span>'+label+'</span></div>';
          if(n==18){sheet.insertAdjacentHTML('beforeend',app)}
          else{
           let body=document.createElement('div');body.className='pagebody';sheet.append(body);
           for(let j=0;j<2;j++){
             let a=articles[n*2+j],h=a.querySelector('h2'),top=document.createElement('div');top.className='top';
             const title=h.firstChild.textContent;
             const extra=(title==='卖炭翁'?'　·　白居易':title==='静夜思'?'　·　李白':title==='蚕妇'?'　·　张俞':'');
             top.innerHTML='<span>'+title+extra+'</span><span>'+h.querySelector('small').textContent+'</span>';
             h.replaceWith(top);
             for(const row of a.querySelectorAll('.row')){
              const line=document.createElement('div');line.className='line';
              line.append(row.querySelector('.num'),row.querySelector('.name'));
              row.prepend(line);
              row.querySelector('.method:empty')?.remove();
             }
             body.append(a);
           }
           function fits(){return body.scrollHeight<=body.clientHeight+1 && [...body.querySelectorAll('article')].every(a=>a.scrollHeight<=a.clientHeight+1)}
           if(!fits())body.classList.add('compact');
           if(!fits())body.classList.add('tight');
           if(!fits())throw Error('overset '+n+' '+body.scrollHeight)
           report.push(body.className);
          }
          const footer=document.createElement('div');footer.className='foot';
          footer.innerHTML='<span>'+(n==18?'中文新闻简化　 /　 输出与架构基线':'C 行保留基模的实际回复，可能重复或混入相邻句。')+'</span><b>'+String(n+1).padStart(2,'0')+' / 19</b>';
          sheet.append(footer);
          if(sheet.scrollHeight>sheet.clientHeight+1||footer.getBoundingClientRect().bottom>sheet.getBoundingClientRect().bottom-23)throw Error('page overflow '+n)
        }return report
        }""",[STYLE,APPENDIX])
        print(info)
        page.pdf(path=str(PDF),prefer_css_page_size=True,print_background=True,tagged=True,outline=True)
        browser.close()
    doc=PdfReader(PDF)
    assert len(doc.pages)==19,len(doc.pages)
    normal=lambda s:re.sub(r'\s+','',s)
    for j,p in enumerate(doc.pages):
        s=normal(p.extract_text())
        assert f'{j+1:02}/19' in s,(j,s[-100:])
        if j==18:
            assert all(w in s for w in ('MySQL','FastAPI','React','输出蒸馏','NF4'))
            continue
        for i in (j*2,j*2+1):
            for k in 'ABCE':
                assert k+str(i+1) in s and normal(rows[i][k]) in s,(i,k,normal(rows[i][k]),s[:490])
    print('verified 144 texts, 19 pages, SHA256',hashlib.sha256(PDF.read_bytes()).hexdigest())
if __name__=='__main__':build()
