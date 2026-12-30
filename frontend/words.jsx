import React,{useEffect,useRef,useState} from 'react'

export function Words(){
 const [text,T]=useState(''),[word,W]=useState(''),[offset,O]=useState(null)
 const [domain,D]=useState('新闻'),[busy,B]=useState(false),[msg,M]=useState(''),[result,R]=useState(null)
 const box=useRef(null)
 function clear(){
   R(null);M('')
   if(location.search)history.replaceState(null,'','/words')
 }
 useEffect(()=>{
   document.title='按需查词 · 中文简化'
   const id=new URLSearchParams(location.search).get('id')
   if(!id)return
   B(true)
   fetch('/api/words/'+encodeURIComponent(id)).then(async res=>{
     if(!res.ok)throw Error()
     const data=await res.json()
     T(data.text);W(data.word);D(data.domain);O(data.offset??null);R({...data,replay:true})
   }).catch(()=>M('查词记录未找到，可以重新输入。')).finally(()=>B(false))
 },[])
 function select(){
   const el=box.current
   const chosen=el.value.slice(el.selectionStart,el.selectionEnd)
   if(/^[一-鿿]{1,8}$/.test(chosen)){
     clear();W(chosen);O([...el.value.slice(0,el.selectionStart).trimStart()].length)
   }
 }
 async function submit(e){
    e.preventDefault()
    if(busy)return
    B(true);clear()
    try{
      const res=await fetch('/api/words',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({text:text.trim(),word:word.trim(),offset,domain})})
      const data=await res.json()
      if(!res.ok)throw Error(data.detail||'服务暂时不可用')
      history.replaceState(null,'','/words?id='+data.id)
      R(data)
    }catch(e){M(e instanceof TypeError?'连接中断，请检查 SSH 后重试。':e.message)}
    finally{B(false)}
 }
 return <main className="wd">
   <nav><strong>中文简化　/　按需查词</strong><a className="report-link" href="/report?version=110">逐句测试报告 ↗</a></nav>
   <header><div className="tag">人工词典优先　·　本地 Qwen3.5-4B 按需生成</div>
    <h1>放回原句，看看怎么换</h1>
    <form onSubmit={submit}>
     <textarea rows={3} maxLength={240} aria-label="原句" ref={box} value={text} disabled={busy}
       onSelect={select} onChange={e=>{clear();T(e.target.value);O(null);W('')}} placeholder="输入原句，选中想换的词，或留空让程序找词。"/>
     <div className="wd-row">
       <input aria-label="目标词" placeholder="目标词（可选）" maxLength={8} value={word} disabled={busy} onChange={e=>{clear();W(e.target.value);O(null)}}/>
       <select aria-label="题材" disabled={busy} value={domain} onChange={e=>{clear();D(e.target.value)}}><option>新闻</option><option>古诗文</option></select>
       <button className="primary" disabled={busy||!text.trim()}>查同义词</button>
     </div>
     <div className="actions"><small>试一试</small>{[['学生将前往公园。','前往'],['工人正在修缮老屋。','修缮']].map(([s,w])=><button type="button" key={w} disabled={busy} onClick={()=>{clear();T(s);W(w);O(null);D('新闻')}}>{w}</button>)}</div>
    </form>
    <small>先看人工词典和同语境记录。都没有合适候选时，才用本地模型。首次加载可能较慢。</small>
   </header>
   {busy&&<div role="status">正在查词，请稍候…</div>}
   {msg&&<div role="alert" className="warn">{msg}</div>}
   {result&&<section className="paper">
     <article className="wd-stats">{result.replay?'已保存的结果 · ':''}{result.rows.length} 个词位　·　生成模型调用 {result.calls} 次　·　{result.seconds.toFixed(2)} 秒</article>
     {!result.rows.length&&<article>没有找到需要处理的词。也可以在原句中选词查询。</article>}
     {result.rows.map(r=><article key={r.start}>
       <h2>{r.old}<small>　{r.origin}</small></h2>
       {r.choices.map(c=><div key={c.word} className="wd-choice"><strong>{c.word}</strong>　<small>{c.exact?'小学词表收录':'可由小学词组成'}　·　BERT 相似度 {c.score.toFixed(3)}</small>
        <div>{result.text.slice(0,r.start)}<mark>{c.word}</mark>{result.text.slice(r.end)}</div></div>)}
       {!r.choices.length&&<div>没有通过筛选的候选，建议保留「{r.old}」。</div>}
       {r.excluded.length>0&&<details><summary>未采用的候选（{r.excluded.length}）</summary>{r.excluded.map(([w,why],i)=><div key={i}>{w}　{why}</div>)}</details>}
     </article>)}
     <article><small>候选只供比较。相似度不能保证同义，请结合原句确认。</small></article>
   </section>}
 </main>
}
