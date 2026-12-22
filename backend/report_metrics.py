"""新闻报告的词库覆盖率、字符编辑距离及可直接渲染的词段。"""
import re,unicodedata
from functools import lru_cache
import jieba
@lru_cache(None)
def tokenizer():
    t=jieba.Tokenizer()
    for word in ('何时能','出示证件'):t.del_word(word)
    for word in ('充电桩','候车区'):t.add_word(word,freq=1000000)
    return t

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s) if c.isalnum())
def diff(a,b):
    a,b=norm(a),norm(b)
    v=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        u=[i]
        for j,y in enumerate(b,1):
            u.append(min(u[-1]+1,v[j]+1,v[j-1]+int(x!=y)))
        v=u
    return v[-1],max(len(a),len(b))
def pct(n,d):return 100*n/d if d else 0.0
# 仅拆分生产性的数词＋量词。保留“一定”“一起”等固定词，不按得分择优分词。
COUNT=re.compile(r'([一二两三四五六七八九十百千万零]+)([个片层位车尺丈轮根条张件朵只棵双把本座间匹块斤])')
LIGHT=re.compile(r'[月阳灯日星烛]光照(?=下|在|到|得|着|来|进|向|上|过|入|出)')

COMPOSITE=re.compile(r'(?:(?:今|昨|明|前|后)天(?:上午|下午|早上|晚上|中午)|每[天年月周]|低下头|抬起头)')
def word_spans(text):
    spans=list(tokenizer().tokenize(text,HMM=False))
    i=0
    while i<len(spans):
        word,start,end=spans[i]
        i+=1
        # 只在词界和明确动词语境中修正“月 / 光照”。不拆“光照充足”“月光照射”。
        if len(word)==1 and i<len(spans) and spans[i][0]=='光照' and LIGHT.match(text,start):
            yield text[start:start+2],start,start+2
            yield '照',start+2,start+3
            i+=1
            continue
        if COMPOSITE.fullmatch(word):
            mid=start+(1 if word.startswith('每') else 2)
            yield text[start:mid],start,mid
            yield text[mid:end],mid,end
        elif match:=COUNT.fullmatch(word):
            yield match[1],start,end-1
            yield match[2],end-1,end
        elif word in ('照下来','照进来','照进去','照过来','照上去') and start>0 and text[start-1]=='光':
            yield '照',start,start+1
            yield word[1:],start+1,end
        elif re.fullmatch('[一-鿿]+',word):
            yield word,start,end

def measure(s,lib):
    terms=[(w,min(lib.get(w,[0]))) for w,_,_ in word_spans(s.replace('[','').replace(']',''))]
    if not terms:raise ValueError('无可评分中文词')
    total=len(terms)
    four=[w for w,l in terms if l==4]
    unknown=[w for w,l in terms if l==0]
    inside=sum(1 for w,l in terms if l in (1,2,3))
    assert total==inside+len(four)+len(unknown)
    return dict(total=total,inside=inside,four=four,unknown=unknown,terms=terms,cover=pct(inside,total))

def segments(text,primary):
    indices=[i for i,c in enumerate(text) if c not in '[]']
    clean=''.join(text[i] for i in indices)
    cursor=0
    for token,start,end in word_spans(clean):
        if token in primary:continue
        a,b=indices[start],indices[end-1]+1
        if cursor<a:yield [text[cursor:a],False]
        for part in re.split(r'([\[\]]+)',text[a:b]):
            if part:yield [part,part[0] not in '[]']
        cursor=b
    if cursor<len(text):yield [text[cursor:],False]

def analyse(code,text,original,primary):
    parts=list(segments(text,primary))
    if ''.join(x for x,_ in parts)!=text:raise ValueError('分词不完整')
    if code=='A':return parts,None
    m=measure(text,primary)
    # 一个词可能被专名括号分成多个标记。按原顺序比对字符，计分仍以词为单位。
    if ''.join(w for w,f in parts if f)!=''.join(m['unknown']):raise ValueError('词库外标记内容不符')
    return parts,dict(inside=m['inside'],total=m['total'],coverage=round(m['cover'],1),
                      outside=round(100-m['cover'],1),difference=round(pct(*diff(original,text)),1))
