"""固定评测集的可核查目标，绝不发送给训练或预测模型。"""
from collections import Counter
from .lex_audit import text
from .report_metrics import measure,norm
from tests.process_inputs import CASES

# 事实清单 | 可解释为更常用说法的原文片段及示例（分号分隔目标，斜线分隔等价表达）。
CARDS="""卖炭老人、南山、砍柴烧炭|伐薪=砍柴
满面烟灰、鬓发花白、手指黑|尘灰=灰尘;苍苍=花白
问卖炭所得的用途|何所营=做什么/干什么/有什么用
收入用在吃饭和穿衣上|口中食=吃的饭/吃饭/吃的食物
卖炭翁衣薄，忧炭价低却盼天冷|忧=担心;炭贱=炭价太低/炭价太便宜
夜雪一尺，清晨驾车碾过冰辙|夜来=夜里/夜晚;晓=天亮/清晨
牛累人饿，日高，在市场南门外泥中歇息|饥=饿;日已高=太阳已经很高/太阳已经升得很高
问两个轻快骑马而来的人是谁|两骑=骑马的人;翩翩=轻快
黄衣者是使者，白衫者是随从|白衫儿=随从/差役/跟班
拿文书称皇命，掉转车头，吆喝牛向北|敕=皇帝的命令/皇命;回车=掉转车头/掉头
一千多斤炭被宫使拉走，卖炭翁无可奈何|千余斤=一千多斤;惜不得=舍不得也没办法/舍不得却没办法
宫使把半匹红纱、一丈绫系在牛头上抵炭价|充炭直=抵炭钱/当作炭钱/抵炭价
明亮月光落在床前|明月光=明亮的月光/很亮的月光
把月光误认成地上的霜，保留不确定语气|疑是=以为/怀疑那是
抬头望明月，注意月光明亮的细节|举头=抬头/抬起头
低头思念故乡|思=思念/想念
河水上涨导致轮渡从8月6日起暂时停航|因=因为;上涨=涨高
恢复运营的时间仍不确定|何时=什么时候;尚未=还没/还不
新增36个充电桩，比原计划少4个|新增=新装/新加
施工方说可能在月底前装完剩余充电桩|余下=剩下;安装完毕=装完
每周三对未成年人免费，需提前预约，不能限于寒假|需=需要/要提前
寒假延续原安排，未改变适用范围|这一=这个
屋顶漏水导致阅览室明天暂停开放|因=因为
图书馆其他区域照常开放|区域=地方/部分
尚未决定是否取消周五运动会|校方=学校;尚未=还没/还不;是否=要不要
若当天上午下雨，比赛就改在室内举行|若=如果
昨天报名120人，实际到场比报名少15人|到场=来的人/实际来
未到场者可在3天内申请退款|未到场=没来的/没有来的/没到场/没有到场
每天只在上午停靠东岛|仅=只
因大风今天上午也不靠岸|受大风影响=因为刮大风/因为有大风
老人带孙子过桥，丢的是孙子的帽子|老者=老人;携=带着;失=弄丢/掉了
老人想下水取帽，船夫阻止，不能改成已下水|欲=想;舟人=船夫;止之=拦住
昨天进城|昨日=昨天
归来时泪水浸湿巾帕，未指明巾的种类|归来=回来;泪=眼泪/泪水
泛指全身穿绸缎的人，衔接下一句|罗绮=绸缎/丝绸
穿绸缎的那类人并非养蚕人|养蚕人=养蚕的人"""

def card(i):
    fact,targets=CARDS.splitlines()[i-1].split('|')
    return fact,{s:t.split('/') for s,t in (v.split('=') for v in targets.split(';'))}

def evaluate(i,src,row,lib):
    fact,targets=card(i)
    a=norm(src)
    if not all(w in a for w in targets):raise ValueError('目标与原句错位')
    y=norm(text(row))
    r=row['review'].copy()
    # 原先已复核的语义错误始终否决。对固定集额外检查具体遗漏。
    checks={
      9:('使者' not in y and '使臣' not in y,'缺失黄衣者的使者身份。'),
      10:('推回' in y,'掉转车头被改成推回车子。'),
      20:('可能' not in y and '也许' not in y and '或许' not in y,'漏掉时间的不确定性。'),
      21:('寒假' in y,'把每周三的常规安排限于寒假。'),
      25:('还没' not in y and '尚未' not in y and '还未' not in y,'是否取消仍未决定。'),
      29:('只' not in y and '仅' not in y,'漏掉仅在上午的限制。')}
    fail,why=checks.get(i,(False,''))
    if not r['failed'] and fail:r.update(faith=2,failed=True,why=why)
    if not r['failed'] and r['faith']==4:
        if i in (17,23) and not any(w in y for w in ('因','所以','导致','使得')):
            r.update(faith=3,why='两件事都在，因果关系只靠读者推断。')
        if i==34 and any(w in y for w in ('毛巾','头巾')):
            r.update(faith=3,why='原句没有指明是哪一种巾。')
    matches=[]
    for old,choices in targets.items():
        if old in y and len(old)>1:continue
        hit=next((s for s in choices if s in y and s not in a),None)
        if hit and not r['failed']:matches.append([old,hit])
    unknown=lambda s:Counter(measure(s,lib)['unknown'])
    extra=list((unknown(text(row))-unknown(src)).elements())
    r.update(fact=fact,targets=list(targets),hits=matches,added=extra,unchanged=a==y,
             previous=row['review']['total'],baseline_vocab=r['vocab'])
    # 用原句作分母的负担分占一半，其余按有明确对应的通俗表达计，避免删掉生词也得满分。
    r['vocab']=round((r['baseline_vocab']+100*len(matches)/len(targets))/2,1)
    r['total']=None if r['failed'] else round((45*r['faith']+20*r['natural']+10*r['brief'])/4+.25*r['vocab'],1)
    return r

def rubric(groups,lib):
    if len(CARDS.splitlines())!=len(groups) or len(groups)!=len(CASES):raise ValueError('评测项目不完整')
    scores={}
    for i,((a,j),g) in enumerate(zip(CASES,groups),1):
        if g['id']!=i or a[j]!=text(g['rows'][0]):raise ValueError('原文顺序错误')
        for row in g['rows'][1:]:
            scores[row['code']+str(i)]=evaluate(i,a[j],row,lib)
    return scores
