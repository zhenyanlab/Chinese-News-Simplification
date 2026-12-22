"""正文必须在标签下一行，占满整行。模拟侧栏、缩放后的窗口、手机和桌面。"""
from backend.core import ROOT
from playwright.sync_api import sync_playwright
import sys

def check(page):
    for width in [760,390,320,790,791,1024,1200]:
        page.set_viewport_size(dict(width=width,height=840))
        page.reload()
        view=page.locator('#view')
        if view.count():view.select_option('ABCDEFGH')
        if page.locator('#include').count():page.locator('#include').check()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        result=page.evaluate("""()=>{
        const rows=[...document.querySelectorAll('.row')];
        let bad=[];
        for(const row of rows){
          const text=row.querySelector('.content').getBoundingClientRect();
          const name=row.querySelector('.name').getBoundingClientRect();
          const box=row.getBoundingClientRect(), css=getComputedStyle(row);
          const space=box.width-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight);
          if(text.width<space-2||text.top<name.bottom-1 || text.right>box.right+1)
              bad.push([row.querySelector('.num').textContent,text.width,space]);
        }
        return [rows.length,bad.length,bad[0]]}""")
        print(width,result)
        assert result[0]>0 and result[1]==0,(width,result)

if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True)
        page=browser.new_page(offline=True)
        for name in sys.argv[1:]:
            page.goto((ROOT/'output'/name).as_uri())
            check(page)
        browser.close()
