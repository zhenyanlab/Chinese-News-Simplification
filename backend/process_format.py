"""4B 基模与输出蒸馏组共用的提示和单句答案格式。"""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

LEGACY_PROMPT_SHA='b7579eb47dd9c41ebf252780ab60d6b29114dbfb65e4d49fe3de7f287efd82bc'
INSTRUCTION='把原句改写成中国小学六年级学生能懂的自然白话。古诗文译成现代汉语，新闻用短句。前后句只供理解，只改写原句。保留事实、否定、数量、语气，用方括号标出专名。只输出改写后的正文，不添加标题、标签、解释或分析。'

def sha(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False).encode()).hexdigest()

def prompt(tok,lines,i):
    before=lines[i-1][-150:] if i else '无'
    after=lines[i+1][:150] if i+1<len(lines) else '无'
    chat=[dict(role='system',content=INSTRUCTION),dict(role='user',content=f'前句：{before}\n后句：{after}\n原句：{lines[i]}')]
    return tok.apply_chat_template(chat,tokenize=False,add_generation_prompt=True,enable_thinking=False)

def check_adapter(meta):
    exp=meta['experiment']
    if (meta['model']!='Qwen3.5-4B' or exp['mode']!='answer' or
        exp['prompt_sha'] not in {sha(INSTRUCTION),LEGACY_PROMPT_SHA}):
        raise ValueError('适配器与提示版本不匹配')

def parse(raw):
    # 已训练的旧适配器可能仍输出格式标记。只移除包围正文的独立标记。
    line=raw.strip()
    line=re.sub(r'^改写\s*[:：]\s*','',line)
    line=re.sub(r'(?<=[。！？…」”\s])改写\s*[:：]$','',line).strip()
    if not line or len(line.splitlines())!=1 or re.match(r'^(改写|解释|分析|标题|原句|答案)\s*[:：]',line):
        return line,'','格式异常'
    return line,'','仅改写'

def target(answer):
    text,_,fmt=parse(answer)
    if fmt!='仅改写' or text!=answer.strip():raise ValueError('目标格式异常')
    return text

def folder(mode='answer'):
    if mode!='answer':raise ValueError('仅支持输出蒸馏')
    return ROOT/'weights'/'compare-v1-4b-answer'
