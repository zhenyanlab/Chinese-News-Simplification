"""检查离线对照报告的内容和逐行对应。"""
from playwright.sync_api import sync_playwright
from backend.core import ROOT
from tests.fixtures import POEM
from collections import Counter
import re

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    page=browser.new_page(offline=True)
    for width in [1200,390]:
        page.set_viewport_size(dict(width=width,height=880))
        def read(stem,count):
            page.goto((ROOT/'output'/stem).as_uri())
            page.reload()
            assert page.locator('article').count()==count
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            return page.locator('article')
        poem=read('maitanweng-abc.html',12)
        assert poem.locator('.a span').all_text_contents()==POEM.splitlines()
        c=poem.locator('.c span').all_text_contents()
        comp=read('student-compare.html',22)
        values=comp.evaluate_all('els=>els.map(a=>[...a.querySelectorAll("p span")].map(x=>x.textContent))')
        assert all(len(r)==4 and all(x.strip() for x in r) for r in values)
        assert [r[3] for r in values[:12]]==c
        assert [r[0] for r in values[:12]]==POEM.splitlines()
        print('PASS',width)
    for j in (1,2,3):
        print('embedded newlines',j,[i for i,r in enumerate(values,1) if '\n' in r[j]])
        numbers=lambda s:Counter(re.findall(r'\d+',s))
        print('digit mismatches',j,[i for i,r in enumerate(values,1) if numbers(r[0])!=numbers(r[j])])
    browser.close()
