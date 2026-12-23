import React,{useEffect,useMemo,useState} from 'react'

const labels={
 A:['原文',''],
 B:['DeepSeek Flash','教师模型'],
 C:['Qwen3.5-4B','原始基模 · 未微调'],
 E:['Qwen3.5-4B','SFT · 输出蒸馏'],
 F:['Qwen3.5-4B','SFT + DPO · 偏好优化'],
 G:['Qwen3.5-4B','SFT + GRPO · 组内相对奖励']
}
const two=x=>String(x).padStart(2,'0')
const textOf=row=>row.parts.map(x=>x[0]).join('')
function readParams(){
 const p=new URLSearchParams(window.location.search)
 return {version:p.get('version')||'',title:p.get('title')||'',q:p.get('q')||'',failed:p.get('failed')==='1'?'1':''}
}
function Line({row,n,controlled,focus,calibration}){
 const {code,parts,metrics:m,review:v}=row
 return <div className={'rp-line rp-'+code+(v?.failed?' rp-failed':'')}>
  <div className="rp-label"><b className="rp-code">{code}{n}</b>
   <div>{labels[code][0]}{labels[code][1]&&<small>{controlled&&code==='E'?'继续 SFT · 优选答案':controlled&&code==='F'?'SFT + DPO · 同源偏好对':code==='G'&&row.replacements?'SFT + GRPO · 难词替换奖励'+(focus?' · 专项语料':'')+(calibration?' · 语义校准':''):labels[code][1]}</small>}</div>
   {m&&<div className="rp-result">
    {v?.failed?<strong className="rp-bad">不合格</strong>:v&&<strong className="rp-total">综合 {v.total.toFixed(1)} 分</strong>}
    <strong className="rp-score">{v?.targets?'词库覆盖':'用词'} {m.coverage.toFixed(1)}{v?.targets?'%':' 分'}</strong>
   </div>}
  </div>
  <div className="rp-content">{parts.map(([text,out],i)=>out?<mark key={i}>{text}</mark>:text)}</div>
  {v?.why&&<div className="rp-reason"><b>{v.failed?'语义错误':'语义提示'}</b>{v.why}</div>}
  {code==='G'&&row.replacements&&<div className="rp-swaps">{v?.failed?'语义不合格，替换不计入':row.replacements.length?'已核实的替换　'+row.replacements.map(([a,b])=>a+' → '+b).join('　·　'):m.difference===0?'原文字词未变':'未核实到有效替换'}</div>}
  {m&&<div className="rp-metric">与原文差异 {m.difference.toFixed(1)}%　·　小学词 {m.inside}/{m.total}　·　词库外 {m.outside.toFixed(1)}%</div>}
  {v?.targets&&<div className="rp-targets">
   <div>事实核对　{v.fact}</div>
   <div>{v.failed?'语义不合格，目标改写不计分':<>通俗表达 {v.hits.length}/{v.targets.length}　{v.hits.map(([s,t])=>s+' → '+t).join('、')||'未命中'}　{v.unchanged?'原文字词未变':''}</>}
   {v.added.length>0&&<>　新增词库外词　{v.added.join('、')}</>}</div>
   </div>}
  {v&&<div className="rp-subscore">忠实度 {v.faith}/4　·　词汇简单度 {v.vocab.toFixed(1)}/100　·　自然度 {v.natural}/4　·　简洁度 {v.brief}/4</div>}
 </div>
}
function Calibration({report}){
 const {held_base:before,held_new:after,cases,dev_new:dev}=report
 const misses=cases.filter(r=>r.held_new[1]>2)
 return <div className="rp-calibration">
  <b>训练评分器独立检查 · {after.pairs} 组正反例</b>
  <div>漏判错误 {before.missed} → {after.missed} 句　·　误拒正确改写 {before.rejected} → {after.rejected} 句　·　两句都判对 {before.correct} → {after.correct} 组</div>
  <small>用另外 {dev.pairs} 组示例校准 DeepSeek Flash 的训练评分。下方展示评分器的判断，网页模型测试仍用原评分标准。</small>
  {misses.map((r,i)=><div key={i} className="rp-missed">仍漏判 · {r.tag}　{r.original} → {r.bad}</div>)}
  <details><summary>查看 {cases.length} 组原句、正例和反例</summary>
    <small>忠实度满分 4 分，3 分及以上通过。红色表示评分器判断有误。</small>
    {cases.map((r,i)=><div key={i} className="rp-pair">
      <b>{i+1} · {r.tag}　{r.original}</b>
      {[r.good,r.bad].map((s,k)=><div key={k}>
        {k?'反例':'正例'}　{s}　<span>忠实度 </span>
        <strong className={(r.held_base[k]>2)!==(k===0)?'rp-missed':''}>{r.held_base[k]}</strong> → <strong className={(r.held_new[k]>2)!==(k===0)?'rp-missed':''}>{r.held_new[k]}</strong>
      </div>)}
    </div>)}
  </details>
 </div>
}
function Appendix({items,hasDpo}){
 return <section id="architecture" className="rp-card rp-app">
  <div className="rp-kicker">原始架构存档　/　PDF 第 19 页</div>
  {items.map(({kind,parts:p},i)=>{
   if(kind==='title')return <h2 key={i}>{p[0]}</h2>
   if(kind==='section')return <h3 key={i}>{p[0]}</h3>
   if(kind==='entry')return <div key={i} className="rp-entry"><b>{p[0]}</b><span>{p[1]}</span></div>
   if(kind==='flow')return <div key={i} className="rp-flow">{p.map((x,j)=>j%3===0?<div key={j}><b>{x}</b><small>{p[j+1]}</small></div>:x==='→'?<span key={j}>→</span>:null)}</div>
   return <div className="rp-note" key={i}>{p.join('')}</div>
  })}
  {hasDpo&&<><h3>网页新增 · F 组</h3><div className="rp-note">在 E 组输出蒸馏（SFT）基础上，用 DeepSeek Flash 生成并评选的 100 对改写做偏好优化（DPO），另用 20 对选择训练轮次。E、F 使用相同的 36 句和提示。原 PDF 保留原有四行。</div></>}
  <a href="#top">回到顶部 ↑</a>
 </section>
}
export function Report(){
 const [params,setParams]=useState(readParams)
 const {title,q,failed,version}=params
 const [copying,setCopying]=useState(false),[number,setNumber]=useState(''),[notice,setNotice]=useState(''),[saving,setSaving]=useState(false)
 const [loaded,setLoaded]=useState(null)
 const selected=loaded?.versions?.find(x=>String(x.version)===loaded.version)
 const target=loaded?.versions?.find(x=>String(x.version)===number)
 async function save(e){
   e.preventDefault()
   if(!selected||saving)return
   setSaving(true);setNotice('')
   try{
     const res=await fetch('/api/experiments',{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({source:selected.version,version:Number(number),digest:selected.digest,replaceGeneration:target?.generation??null})})
     if(!res.ok){setNotice(res.status===409?'版本已变动，请刷新后重试。':'保存失败，请检查版本号。');return}
     setCopying(false);update({version:number})
   }catch{setNotice('连接失败，请刷新后核对版本。')}finally{setSaving(false)}
 }
 const [classic,setClassic]=useState(false)
 const original=loaded&&(!version||version===loaded.version)?loaded:null
 const rubric=original?.config?.rubric
 const precise=!!rubric&&!classic
 const data=useMemo(()=>!precise?original:{...original,groups:original.groups.map(g=>({...g,
   rows:g.rows.map(r=>r.code==='A'?r:{...r,review:rubric[r.code+g.id]})
 }))},[original,precise,rubric])
 const [error,setError]=useState(false),[tick,retry]=useState(0)
 function update(change){
   const next={...params,version:version||loaded?.version||'',...change}
   const p=new URLSearchParams(Object.entries(next).filter(([,v])=>v))
   window.history.replaceState(null,'',p.toString()?'/report?'+p.toString():'/report')
   setParams(next)
   if(window.scrollY>document.querySelector('.rp-filters').offsetHeight)window.scrollTo(0,0)
 }
 useEffect(()=>{
   document.title='逐句测试报告 · 中文新闻简化'
   const url=new URL(window.location.href)
   if(url.searchParams.has('edition')){
     url.searchParams.delete('edition')
     window.history.replaceState(null,'',url)
   }
   const cancel=new AbortController()
   setError(false)
   fetch('/api/report/latest'+(version?'?version='+encodeURIComponent(version):''),{signal:cancel.signal}).then(async res=>{
     if(!res.ok)throw new Error()
     const body=await res.json()
     if(body.edition!=='latest'||!body.groups?.length)throw new Error()
     if(version&&version!==body.version)throw new Error()
     if(!cancel.signal.aborted)setLoaded(body)
   }).catch(()=>{if(!cancel.signal.aborted)setError(true)})
   return ()=>cancel.abort()
 },[tick,version])
 const ready=!error&&!!data
 const titles=useMemo(()=>[...new Set(data?.groups.map(g=>g.title))],[data])
 const grpo=data?.config?.models?.grpo
 const focus=grpo?.focus,calibration=grpo?.calibration
 const [prior,current]=data?.config?.replacement_audit?.results||[]
 const reviews=data?.groups.flatMap(g=>g.rows.map(r=>r.review).filter(Boolean))||[]
 const hits=useMemo(()=>{
  const term=q.trim().toLowerCase(),number=/^([abcefg])(\d+)$/i.exec(term)
  return (data?.groups||[]).filter(g=>(!failed||g.rows.some(r=>r.review?.failed))&&(!title||g.title===title)&&(!term||
   (number?g.id===Number(number[2])&&g.rows.some(r=>r.code===number[1].toUpperCase()):g.title.includes(term)||g.author.includes(term)||g.rows.some(r=>textOf(r).toLowerCase().includes(term)))))
 },[data,q,title,failed])
 return <main id="top" className="rp">
  <div className="rp-top"><a href="/">← 新闻简化工作台</a><span>逐句测试报告</span></div>
  <div className="rp-head">
   <h1>Qwen3.5-4B 逐句测试报告</h1>
   <div className="rp-tools">
   <a href="#architecture">架构与方法 ↓</a><a href="/api/report/source.pdf" target="_blank" rel="noreferrer">查看原 PDF ↗</a></div>
   <div className="rp-experiments">
    <label>实验版本 <select aria-label="实验版本" disabled={saving} value={version||loaded?.version||'original'} onChange={e=>{setCopying(false);update({version:e.target.value})}}>
     {loaded?.versions?.map(x=><option key={x.version} value={x.version}>{x.version}</option>)}
     <option value="original">原始对照</option>
    </select></label>
    {ready&&selected&&<button className="rp-new" onClick={()=>{setNumber(String(Math.max(...data.versions.map(x=>x.version))+1));setCopying(!copying);setNotice('')}}>{copying?'取消':'＋ 新增版本'}</button>}
    {ready&&selected?.copiedFrom&&<span>复制自 {selected.copiedFrom}，沿用复制时的数据和权重</span>}
   </div>
   {copying&&ready&&<form className="rp-copy" onSubmit={save}>
    <label>目标版本 <input aria-label="目标版本" required pattern="[1-9][0-9]{0,5}" inputMode="numeric" value={number} onChange={e=>{setNumber(e.target.value);setNotice('')}}/></label>
    <button disabled={saving||!number||number===data.version}>{target?'确认覆盖 '+number:'创建版本'}</button>
    <span>{number===data.version?'请选择其他编号。':target?'将用当前实验替换目标版本，旧结果保留备查。':'复制当前配置、样本、权重与结果，不启动训练。'}</span>
    {notice&&<strong role="alert">{notice}</strong>}
   </form>}
   {ready&&data.config&&<details className="rp-config"><summary>{grpo?'E 组继续训练 GRPO':'同条件对照'} · 训练 {data.config.models.sft.train} 对 · 验证 {data.config.models.sft.valid} 对 · 测试 {data.groups.length} 句</summary>
     <div className="rp-note">E 和 F 从同一份蒸馏权重出发。E 继续学习优选答案，F 比较优选与淘汰答案。两组学习率 {data.config.models.sft.lr}，批量 {data.config.models.sft.batch}，随机种子 {data.config.models.sft.seed}。</div>
     <div className="rp-note">{focus?`G 数据 ${data.config.data_sha.slice(0,12)}　·　E、F 数据 ${data.config.models.sft.data_sha.slice(0,12)}`:`数据 ${data.config.data_sha.slice(0,12)}`}　·　E 权重 {data.config.models.sft.adapter_sha.slice(0,12)}　·　F 权重 {data.config.models.dpo.adapter_sha.slice(0,12)}</div>
     {grpo&&<div className="rp-note">G 在本页 E 权重上追加一轮 GRPO。每句采样 {grpo.group} 个答案，组内比较奖励，共更新 {grpo.updates} 次，学习率 {grpo.lr}，KL 系数 {grpo.beta}。训练奖励参考 DeepSeek Flash 的事实和可读性评判、词库外词数及冗余长度。G 权重 {grpo.adapter_sha.slice(0,12)}。G 比 E、F 多一轮训练。</div>}
    </details>}
   <div className="rp-note"><mark>黄色</mark> 表示小学词库外的词，包含初中词和未收录词。</div>
   {rubric&&<div className="rp-mode"><b>{precise?'事实与简化评分':'原评分'}</b>
     <button type="button" onClick={()=>setClassic(!classic)}>{precise?'查看原评分':'返回事实与简化评分'}</button>
     {precise&&<div>先核对原意，再检查目标词是否换成通俗说法。词库覆盖率仅作参考，原文不打分。</div>}
   </div>}
   {reviews.length>0&&<div className="rp-note rp-overview">DeepSeek Flash 初评，Codex 复核语义。共 {reviews.length} 条改写，<b>{reviews.filter(v=>v.failed).length} 条不合格</b>。语义错误时不计综合分。</div>}
   {grpo&&<div className="rp-note rp-compare">36 句中不合格的条数　{['E','F','G'].map((code,i)=><span key={code}>{['E · SFT','F · SFT + DPO','G · SFT + GRPO'][i]} <b>{data.groups.filter(g=>g.rows.some(r=>r.code===code&&r.review?.failed)).length}</b>　</span>)}</div>}
   {prior&&current&&<div className="rp-replacement">
    <b>G 组对比　版本 {focus?.baseline??101} → 本次实验</b>
    {focus&&<div className="rp-corpus">{calibration?'本次只校准 G 组训练用的语义评分器。沿用上一版语料，含':'本次只更换 G 组训练语料。'}{grpo.train-focus.classic} 句模拟短讯、{focus.classic} 句仿古练习，覆盖 {focus.unique} 个不同难词。验证集、测试集和奖励公式不变。</div>}
    {calibration&&<Calibration report={calibration}/>}
    {calibration&&<b>模型输出测试 · {data.groups.length} 句</b>}
    <div>有效替换 {prior.swaps} → {current.swaps} 处　·　有替换的句子 {prior.changed} → {current.changed} 句　·　原文字词未变 {prior.copies} → {current.copies} 句　·　语义不合格 {prior.failed} → {current.failed} 句</div>
    <small>同一批 {data.groups.length} 句经 DeepSeek Flash 对齐、Codex 复核。每句同一难词只计一次，语义不合格不计替换。训练时替换奖励最高加 {grpo.replacement_bonus}，不计入网页综合分。</small>
   </div>}
   <details><summary>评分说明</summary><div className="rp-note">A 为原文，不打分。{reviews.length>0&&<>忠实度 4 为忠实，3 为细节偏差，0–2 为关键遗漏、事实改变、串句或无关，判为不合格。综合分由忠实度 45%、词汇简单度 25%、自然度 20%、简洁度 10% 加权，各项先换算成百分制。词汇基础分用 1 减去改写中词库外词数与原句词数的比值，乘 100，最低 0 分，原句不足 6 词按 6 词算。{precise?'词汇简单度取基础分和通俗表达命中率的平均值。每句预设目标及等价说法，同一目标只计一次，未收录的同义表达可能漏计。通俗表达与 G 组严格按词库核实的替换分开统计。新增词库外词按原句和改写的分词差额列出，可能含专名。':'词汇简单度等于基础分。'}加入简单词不能提高这项分数。模型评审可能误判。</>}小学词库覆盖率按改写中的词次计算。词库含 11,677 个词，来源为《义务教育常用词表（草案）》一至三级。原文差异度按忽略标点、空格后的字符编辑距离除以较长句的长度计算。古诗、专名可能分词不准，用词分不能衡量原意是否保留。</div></details>
  </div>
  <nav className="rp-filters" aria-label="筛选报告">
   <select aria-label="选择篇目" value={title} onChange={e=>update({title:e.target.value})}>
    <option value="">全部篇目</option>{titles.map(t=><option key={t}>{t}</option>)}
   </select>
   <input type="search" aria-label="搜索正文或编号" placeholder="搜索正文或编号，如 E1" value={q} onChange={e=>update({q:e.target.value})}/>
   {reviews.length>0&&<button className="rp-only" aria-pressed={!!failed} onClick={()=>update({failed:failed?'':'1'})}>只看不合格</button>}
   <button onClick={()=>update({q:'',title:'',failed:''})}>重置</button>
   {ready&&<output>{hits.length} 组 · 每组 {data.groups[0].rows.length} 行</output>}
  </nav>
  {error?<div className="rp-card rp-empty" role="alert">报告读取失败。<a href="/report">返回默认版本</a>　<button onClick={()=>retry(x=>x+1)}>重试</button></div>:
   !ready?<div className="rp-empty" role="status">正在读取报告…</div>:<>
    {!hits.length&&<div className="rp-card rp-empty">未找到匹配的句子。请更换关键词或重置筛选。</div>}
    {hits.map(g=><article key={g.id} className="rp-card" data-id={g.id}>
      <h2>{g.title}{g.author?' · '+g.author:''}<small>第 {g.line} / {g.count} 句　·　总序号 {two(g.id)}</small></h2>
      {g.rows.map(row=><Line key={row.code} n={g.id} row={row} focus={focus} calibration={calibration} controlled={!!data.config}/>)}
    </article>)}
    <Appendix items={data.appendix} hasDpo={!data.config&&data.groups[0].rows.some(r=>r.code==='F')}/>
   </>}
 </main>
}
