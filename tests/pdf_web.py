"""将 PDF 正文与原始导出核对，再按相同的分词边界渲染黄色标记。"""
import re
from html import escape
from backend.report_metrics import segments

def highlight(text,lib):
    return ''.join('<mark>'+escape(s)+'</mark>' if flag else escape(s) for s,flag in segments(text,lib))

def snapshot(rows,read):
    from tests.baseline_pdf import APPENDIX,PDF,PdfReader
    norm=lambda s:re.sub(r'\s+','',s)
    pages=[norm(p.extract_text()) for p in PdfReader(PDF).pages]
    if len(pages)!=19:raise ValueError('版本页数不符')
    archived=[]
    for j,(row,base,tuned) in enumerate(zip(rows,read('process-base'),read('process-answer'),strict=True)):
        assert base[0]==tuned[0]==row['A']
        item=dict(row,C=base[1],E=tuned[2])
        if not j%2:
            body=pages[j//2]
            pos=0
        for code in 'ABCE':
            pos=body.index(code+str(j+1),pos)
            phrase=norm(item[code])
            pos=body.index(phrase,pos)+len(phrase)
        archived.append(item)
    app=APPENDIX.replace('使用纯正文提示，仍可能重复或混入相邻句。','完整保留模型返回的文字，包括重复、串句和空的“改写：”标记。')
    assert norm(re.sub(r'<[^>]+>','',app)) in pages[-1]
    return archived,app

WEB_CSS="""
mark{background:#ffe367;color:inherit;padding:0;border-radius:2px;box-decoration-break:clone;-webkit-box-decoration-break:clone;print-color-adjust:exact}
.tip mark{padding:1px 4px}.tip{text-wrap:pretty}mark+mark{box-shadow:inset 1px 0 #fff9da}.tools{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin:12px 0 6px}
a{color:#076359;text-underline-offset:3px}#edition{font-size:14px;color:#07584d;font-weight:600}
#search{padding:8px 10px;border:1px solid #b7c6c2;border-radius:7px;width:155px;min-width:0;font:inherit;font-size:14px}
#architecture{background:white;border:1px solid #d0dedb;border-radius:12px;margin:24px 0;padding:20px;scroll-margin-top:120px}
#architecture h1{font-size:24px}#architecture h2{background:none;font-size:18px;color:#0a6756;padding:14px 0 6px}
.entry{display:grid;grid-template-columns:minmax(180px,24%) 1fr;gap:12px;padding:12px 0;border-bottom:1px solid #e2e9e7}
.entry b,.flow b{color:#145951}.flow{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;text-align:center;background:#ecf7f3;border-radius:8px;padding:16px}
.flow small{display:block}.note{margin:7px 0}
@media(max-width:680px){nav{position:static}#architecture{padding:14px}.entry{display:block}.entry b{display:block;margin-bottom:4px}
.flow{display:grid;grid-template-columns:1fr}.flow div{background:white;padding:6px;border-radius:5px}.tools{gap:10px}#search{width:128px}}
@media print{nav,.tools,header details{display:none}.row{break-inside:avoid}#architecture{break-before:page}}
"""
SCRIPT="""
const id=x=>document.getElementById(x),group=id('group'),edition=id('edition'),box=id('search'),list=id('list');
const snapshots={pdf:list.innerHTML,latest:id('newer').innerHTML};
function display(){let count=0;
 const q=box.value.trim().toLowerCase();
 for(const el of list.querySelectorAll('article')){
  el.hidden=(!!group.value&&group.value!==el.dataset.group)||(!!q&&![...el.querySelectorAll('h2,.content,.num')].some(x=>x.textContent.toLowerCase().includes(q)));
  if(!el.hidden)count++;
 }
 document.querySelector('output').textContent=count+' 组 · 每组 4 行';
 window.scrollTo(0,0)
}
function choose(){
 const v=location.hash==='#latest'?'latest':'pdf';
 edition.value=v;list.innerHTML=snapshots[v];
 id('version').textContent=v==='pdf'?'PDF 原版保留历史回复，标黄和分数由网页补充。':'复测版使用纯正文提示。模型仍可能混入相邻句。';
 display();
}
edition.onchange=()=>{location.hash=edition.value};
group.onchange=display;box.oninput=display;
id('reset').onclick=()=>{group.value='';box.value='';display()};
window.addEventListener('hashchange',()=>{if(['#latest','#pdf',''].includes(location.hash))choose()});
id('jump').onclick=ev=>{ev.preventDefault();id('architecture').scrollIntoView()};
id('back').onclick=ev=>{ev.preventDefault();window.scrollTo(0,0)};
choose();
"""
