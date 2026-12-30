"""独立探针。正反例只用于评测，不传标签。需要远端 .qlora 的本地 Qwen3-8B。"""
from backend.j_data import gpu
CASES=[
('列车即将抵达车站。','抵达','到达','离开'),
('村民正在种植小麦。','小麦','麦子','水稻'),
('记者询问了司机。','询问','问','回答'),
('馆内禁止吸烟。','禁止','不准','允许'),
('小林购买了两本书。','购买','买','卖'),
('学生须在周一交作业。','周一','星期一','周二'),
('工人修理机器。','修理','维修','拆除'),
('他从家乡返回学校。','返回','回到','离开'),
('活动因雨推迟。','推迟','延期','取消'),
('小狗躲在树后。','树后','树的后面','树前'),
('儿童可以免费入场。','儿童','孩子','成年人'),
('工作人员正在清扫街道。','清扫','打扫','拓宽')]
def main():
    tasks=[]
    expected=[]
    for sentence,word,positive,negative in CASES:
        a=sentence.index(word)
        for candidate,ok in [(positive,True),(negative,False)]:
            tasks.append([sentence,a,a+len(word),candidate])
            expected.append(ok)
    scores=gpu('j_verify',tasks)
    passed=blocked=0
    for item,truth,p in zip(tasks,expected,scores,strict=True):
        good=min(p)>0
        if good!=truth:print('Mismatch',item,truth,p)
        passed+=good and truth
        blocked+=not good and not truth
    print('accepted positives',passed,'of',len(CASES),'blocked negatives',blocked,'of',len(CASES))
if __name__=='__main__':main()
