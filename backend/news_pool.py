"""短讯素材。模拟稿单独标明，时事稿对照来源复核。"""
from concurrent.futures import ThreadPoolExecutor,as_completed
from .reading_pool import pool,SYSTEM

SCENES="""社区食堂增设小份菜|居民反映剩饭多，称重统计改用小份选择，试行后仍可点大份
图书馆周末延时开放|分区开放夜间阅览室，闭馆前仍可自助还书，儿童借阅区时间不变
校园气象站连续观测|轮班记录雨量，补上缺测标记，区分测量和推测
公交接驳末班车调整|夜班工人换乘需求，调整工作日末班车，节假日另行公布
旧厂房变身体育馆|利用旧有结构，居民分时预约，部分设施仍待开放
菜市场推行循环菜篮|摊位共用归还点，押金退还，周末试点范围
校园午休座椅试用|不同身高学生试坐，提出调整意见，后续采购尚未决定
雨水花园改造完成|低洼地蓄水渗水，暴雨时仍有积水风险，记录水位
博物馆推出触摸展品|视障观众体验复制品，讲解员培训，文物原件仍在展柜
社区增开课后托管班|家长接送难，试点分年龄活动，报名人数超过名额时按需安排
快递包装回收试点|纸箱二次使用，个人信息遮盖，破损纸箱另行回收
跨河渡船恢复通航|码头维修，分批开放，遇大雾仍需调整班次
学校运动场错时共享|放学后向附近居民开放，教学期间关闭，周末比赛例外
农田灌溉改用滴灌|农户对比两块试验田，节水尚难判断产量变化
大剧院推出公益排练场次|学生旁听排练，正式演出不含在内，余票再分配
山区邮路试行客货同运|利用空闲行李舱运送农货，优先保障乘客行李
古树普查引入电子档案|统一编号，复查树龄估计，养护记录可追溯
中学开设家电维修体验课|师傅示范拆解废旧收音机，学生只观察和分类零件
海岛淡水运输方式调整|增设储水设施，淡水船随天气调整到港时间
老街招牌修缮征集老照片|居民提供旧影，辨认年代，无法确认处保留现状
公园夜间照明分区管理|主路照明不变，林地边缘减少光照，跟踪昆虫情况
社区开设流动理发点|面向行动不便居民，上门服务另约，登记需求
乡村学校共享音乐课|线上合唱，音频延迟，改为先分声部录制再合成
城市绿道新设里程标识|跑步爱好者志愿测距，临时绕行段不计入总长
稻田收割机跨村调度|天气预报改变作业顺序，先收成熟地块，按实际作业结算
城市书房提供隔音座位|解决朗读与自习冲突，按时段预约，管理员记录使用情况"""
SYSTEM['draft']='''根据材料写一篇规范、信息密集而自然的中文短新闻原稿，用于逐句简化训练。返回JSON {"lines":["第一句。","第二句。"]}。写13个完整单句，每句32至37字，含标点全文420至470字，禁止标题和换行。注意每句仅有一个结尾句号。合理使用书面新闻措辞和复句，表达各异，不写评论套话。模拟稿可虚构具体细节，使用常见称呼，不虚构真实机构及地名。时事稿严格依据材料，独立撰写，避免复用来源整句，改换叙述角度和行文顺序，不得虚构细节、效果、动机、出处、引语、日期或数据，保留限定条件。对照上次反馈修订。'''
SYSTEM['verify']='''核查新闻稿相对于给定材料的忠实度，逐句找出没有来源的事实、推论与数字，仅返回JSON {"errors":["具体问题"]}。全部有依据返回空数组。'''
def generate(db,ask,real=False):
    if real:
        import json,sys,base64
        items=json.loads(base64.b64decode(sys.stdin.readline().strip()))
    else:
        items=[(x.split('|')[0],'原创模拟新闻 · 非真实事件',x.split('|')[1]) for x in SCENES.splitlines()]
    known={d['title'] for d in pool(db)}
    def draft(item):
        title,src,notes=item
        cat='时事' if real else '新闻'
        data=dict(类型='时事稿' if real else '模拟稿',标题=title,材料=notes)
        if real:
            data['要求']='每句约35字，若材料不足以写13句，则详述其中的具体事实，保持上下文完整。禁止写材料以外的推测。'
        for j in range(4):
            try:
                lines=ask('draft',data)['lines']
                if not isinstance(lines,list) or not all(isinstance(x,str) for x in lines):continue
                lines=[s.strip() for s in lines]
                n=len(''.join(lines))
                if n>500 and len(lines)>12:
                    while n>500 and len(lines)>12:
                        n-=len(lines.pop())
                data.update(上次=lines)
                if not 400<=n<=500 or not all(s.endswith('。') and s.count('。')==1 for s in lines):
                    data.update(反馈=f'上次{n}字。请调整到440字左右，至少400，最多500。每行以唯一句号结尾。')
                    continue
                if real:
                    errors=ask('verify',dict(材料=notes,短讯=lines))['errors']
                    if errors!=[]:
                        data.update(反馈=errors)
                        continue
                return cat,title,src,lines
            except (RuntimeError,ValueError,KeyError):continue
        print('draft skipped',title,flush=True)
    with ThreadPoolExecutor(max_workers=6) as tp:
        for job in as_completed([tp.submit(draft,x) for x in items if x[0] not in known]):
            if job.result():yield job.result()
