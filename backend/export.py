"""将已保存的对照导出为可断网打开的报告与纯文本。"""
import hashlib,sys,uuid
from html import escape
from .core import ROOT,prepare,sentences,validate
from .db import Store
from .reader import EXPECTED,URL

def display_keys(item):
    student=item.get('student')
    if not student:return 'ab'
    return 'abce' if student.get('layout')=='abce' else 'abc'

def render(item,*,audit=False):
    rows=item['rows']
    keys=display_keys(item)
    if not rows or any(not isinstance(r.get(k),str) or not r[k].strip() for r in rows for k in keys):
        raise ValueError('对照内容不完整')
    if not audit and (item['status']!='ready' or any(r['issues'] for r in rows)):
        raise ValueError('还有未解决的核对问题')
    if [r['id'] for r in rows]!=list(range(1,len(rows)+1)) or [r['a'] for r in rows]!=sentences(prepare(item['raw'])):
        raise ValueError('原句缺失或顺序有误')
    if not audit and any(validate(r['a'],r['b'],item['names']) for r in rows):
        raise ValueError('改写核对失败')
    source=''
    if item.get('url')==URL:
        if hashlib.sha256(item['raw'].encode()).hexdigest()!=EXPECTED:raise ValueError('原文校验失败')
        source=f' · <a href="{URL}">甘肃日报原文 ↗</a>'
    title=escape(item.get('title','中文新闻逐句对照'))
    style=(ROOT/'frontend/style.css').read_text(encoding='utf-8')
    extra='　 C '+escape(item['student']['name']) if 'c' in keys else ''
    note=' · C 只做规则检查，未人工修订' if 'c' in keys else ''
    if 'e' in keys:
        extra='　 C Qwen3.5-4B 未微调　 E Qwen3.5-4B 输出蒸馏'
        note=' · C 和 E 仅作规则检查'
    if audit:note+=' · 评测稿，供逐句核对'
    html=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 逐句对照</title><style>{style}</style>
<main><header><div class="tag">中文简化　/　逐句对照　·　{len(rows)} 组</div><h1>{title}</h1>
<div class="meta">A 原文　 B DeepSeek Flash{extra}　 [ ] 标出专名{source}</div>
<small>面向小学六年级 · 未使用词表{note}</small></header><div class="paper">"""
    lines=[]
    for r in rows:
        html+='<article>'
        for k in keys:
            label=k.upper()+str(r['id'])
            lines.append(label+'　'+r[k])
            html+=f'<p class="{k}"><b>{label}</b><span>{escape(r[k])}</span></p>\n'
        for label,issues in [('B',r['issues']),('C',r.get('c_issues',[])),('E',r.get('e_issues',[]))]:
            for issue in issues:
                warning=label+' 待核对　'+issue
                html+=f'<div class="warn">{escape(warning)}</div>'
                lines.append(warning)
        lines.append('---')
        html+='</article>\n'
    return html+'</div></main></html>', '\n'.join(lines)+'\n'

def main():
    with Store().server() as s:
        item=s.get(uuid.UUID(sys.argv[1]).hex)
    stem='news-'+display_keys(item)
    write_report(item,stem)

def write_report(item,stem,*,audit=False):
    keys=display_keys(item)
    html,plain=render(item,audit=audit)
    dest=ROOT/'output'
    dest.mkdir(exist_ok=True)
    pagefile=dest/(stem+'.html')
    pagefile.write_text(html,encoding='utf-8')
    txt=dest/(stem+'.txt')
    txt.write_text(plain,encoding='utf-8-sig')
    assert txt.read_text(encoding='utf-8-sig')==plain
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page(offline=True)
        page.goto(pagefile.as_uri())
        for width in [1200,390]:
            page.set_viewport_size(dict(width=width,height=850))
            page.reload()
            assert page.locator('article').count()==len(item['rows'])
            assert page.locator('article b').all_text_contents()==[k+str(r['id']) for r in item['rows'] for k in keys.upper()]
            assert page.locator('article span').all_text_contents()==[r[k] for r in item['rows'] for k in keys]
            assert page.evaluate('document.body.scrollWidth<=innerWidth && [...document.querySelectorAll("article")].every(a=>[...a.querySelectorAll("p")].every((p,i,l)=>!i||l[i-1].getBoundingClientRect().bottom<=p.getBoundingClientRect().top))')
            print('offline OK',width,len(item['rows']))
        browser.close()
    for path in [pagefile,txt]:
        print(path.name,hashlib.sha256(path.read_bytes()).hexdigest())

if __name__=='__main__':main()
