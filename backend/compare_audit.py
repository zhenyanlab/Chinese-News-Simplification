"""只在评审完成后使用。按原句和输出校对，不按模型修分。"""
from .report_metrics import norm
from .publish_h import text

def history(cfg,old):
    known={}
    for g in old:
        for r in g['rows'][1:]:
            v=cfg['rubric'].get(r['code']+str(g['id']))
            if v and v['failed']:
                known[(text(g['rows'][0]),text(r))]=(v['faith'],v['why'])
    return known

def review(known,src,dst,verdict):
    v={**verdict}
    x,y=norm(src),norm(dst)
    reason=''
    if (src,dst) in known:
        faith,why=known[src,dst]
        if faith<v['faith']:
            v.update(faith=faith,why=why)
            reason='108 版同句复核'
    if v['faith']>2 and x!=y:
        issues=[
            ('每周三免费向未成年人开放' in x and '寒假' not in x and '寒假' in y,'原句没有寒假限制，改写缩短了适用时间。'),
            ('卖炭' not in x and '心忧炭贱' in x and '心中炭贱' in y,'“心中”未表达卖炭翁担心炭价低。'),
            ('叱牛' in x and '骂牛' in y,'吆喝赶牛改成了骂牛，动作发生变化。'),
            ('充炭直' in x and '换炭直' in y,'用绸缎抵作炭钱变成了换取炭钱。'),
            ('屋顶修好' in x and '屋顶修完' in y,'修完不保证修好，搬回去的条件发生了变化。'),
            ('义诊' in x and not any(w in y for w in ('义诊','免费','不收钱','不收费')),'“义诊”包含免费诊疗的意思，改写遗漏了这一信息。'),
            ('滴灌' in x and '喷灌' in y,'滴灌和喷灌是不同的灌溉方式。'),
            ('分批离场' in x and '分组离开' in y,'分组离开并未说明分批先后离开。'),
            ('欣然起行' in x and y.endswith('欣然起身'),'起身不等于出发，漏掉了走出去的动作。'),
            ('念无与为乐者' in x and y.startswith('念无人便至'),'缺少一起游乐的人被改成了没有人。'),
            (x=='此物最相思' and y=='此物最想念','红豆寄托思念，改写把物品写成了正在想念的主体。')]
        for flag,why in issues:
            if flag:
                v.update(faith=2,why=why)
                reason='本轮同题复核'
                break
    return v,reason
