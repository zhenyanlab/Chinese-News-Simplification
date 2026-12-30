import React,{useEffect,useMemo,useState} from 'react'

const labels={
 A:['原文',''],
 D:['人工词典','LTP · BERT 排序'],
 K:['按需补词','人工词典优先 · 本地 Qwen3.5-4B 补缺 · BERT 排序'],
 B:['DeepSeek Flash','教师模型'],
 C:['Qwen3.5-4B','原始基模 · 未微调'],
 E:['Qwen3.5-4B','SFT · 输出蒸馏'],
 F:['Qwen3.5-4B','SFT + DPO · 偏好优化'],
 J:['混合候选','小学词表提示 · 本地 4B 生成 · 8B 复核 · BERT 排序'],
 I:['本地 Qwen3.5-4B','只生成替换候选 · BERT + 规则'],
 H:['传统 NLP + BERT','LTP · 小学词库 · 规则简化'],
 G:['Qwen3.5-4B','SFT + GRPO · 组内相对奖励']
}
const posName={n:'名词',v:'动词',nh:'人名',ns:'地名',ni:'机构',nt:'时间词',nl:'处所词',nd:'方位词',m:'数词',q:'量词',u:'助词',a:'形容词',p:'介词',d:'副词',r:'代词',c:'连词',z:'状态词',i:'成语',b:'区别词'}
const relName={SBV:'主谓',VOB:'动宾',HED:'核心',ATT:'定中',ADV:'状中',COO:'并列',POB:'介宾',RAD:'右附加',LAD:'左附加',CMP:'补语',DBL:'兼语',IOB:'间宾',FOB:'前置宾语'}
const outsideCount=rows=>rows.reduce((n,r)=>n+r.metrics.total-r.metrics.inside,0)
const meanCover=rows=>(rows.reduce((n,r)=>n+r.metrics.coverage,0)/rows.length).toFixed(2)
function HTrace({trace,local}){
 const {tokens,steps,rule,lexical}=trace
 const changed=steps.filter(r=>r.chosen)
 const missing=tokens.filter(t=>t.pos!=='wp'&&!t.locked&&!t.inside&&!steps.some(r=>r.start<=t.start&&r.end>=t.end))
 return <div className="rp-htrace">
   <div className="rp-hresult">{changed.length?changed.map(r=>r.old+' → '+r.chosen).join('　·　'):'未替换词语'}　·　{rule.split(' · ')[1]}</div>
   <details>
    <summary>查看词性、句法和 BERT 候选</summary>
    <div className="rp-hpanel">
     <b>1　LTP 分词与依存关系</b>
     <div className="rp-htokens">{tokens.map((t,i)=>t.pos==='wp'?null:<span key={i}><strong>{t.word}</strong> {posName[t.pos]||t.pos} {t.locked?'· 保护':''}
       <small>{relName[t.rel]||t.rel}{t.head?' → '+tokens[t.head-1].word:'词'}</small></span>)}</div>
     <b>2　替换依据</b>
     {steps.map(r=><div className="rp-hstep" key={r.start}>
       <strong>{r.old} → {r.chosen||'保留'}</strong>　{r.inside?'小学词':'未整词收录'} · 词频 {r.freq.toFixed(2)} · {r.extra?'仅供查看，不参与替换':r.why}
       {r.origins&&<div className="rp-jwords">
          <div><b>生成前给 4B 的参考</b>　{r.primary.length||r.phrases.length?<span>整词收录　{r.primary.join('、')||'无'}　·　可由表内词组成　{r.phrases.join('、')||'无'}</span>:'无匹配，复用原候选'}</div>
          <div>4B 未给词表　{r.plain.words.join('、')||'无'}</div>
          <div>4B {r.primary.length||r.phrases.length?'参考词表':'复用结果'}　{r.guided.words.join('、')||'无'}</div>
          <div><b>合并后逐词检查</b>　8B 交换词序判断两次</div>
          {r.words.map(w=><div className="rp-jcheck" key={w}><b>{w}</b>　{r.origins[w].join(' + ')}　·　8B {r.checks[w].every(x=>x>0)?'两次均同意':'未通过'}　{r.excluded.find(e=>e[0]===w)?.[1]||'进入 BERT 排序'}</div>)}
          {!r.words.length&&'没有候选'}
       </div>}
       {r.words&&!r.origins&&<div className="rp-icandidates"><b>{r.extra?'补查 · 仅展示':'本地 Qwen 候选'}</b>　{r.words.join('、')||'无'}<br/>模型判断的词义　{r.sense}
        {!r.extra&&r.excluded.map(([word,why])=><div key={word}>排除「{word}」　{why}</div>)}
       </div>}
       {r.choices.map(c=><div key={c.word}>{c.word}　{c.mlm!=null&&<span>{c.origin} · 掩码分 {c.mlm.toPrecision(3)}{c.predicted?' · 预测命中':''}　</span>}相似度 {c.cos.toFixed(3)}　词频 {c.freq.toFixed(2)}　{c.simple?'可用小学词组成':'含库外词'}　排序分 {c.score.toFixed(3)}　{c.reject||(c.word===r.chosen?'已选':'未选')}</div>)}
       {!r.words&&r.proposals?.length>0&&<small>掩码预测未通过同义筛选　{r.proposals.join('、')}</small>}
     </div>)}
     {!steps.length&&<div>未命中可替换的词条，保留原词。</div>}
     {!!missing.length&&<div>词典未覆盖的词库外词　{missing.map(t=>t.word).join('、')}</div>}
     {trace.engine==='news'?<p>新闻候选按词段相似度、掩码分、词频、词库覆盖与长度排序。掩码分为各字预测概率的几何平均，不能代表同义。{local?'本地候选须通过规则检查，相似度至少 0.56，且不能增加词库外词次。':'自动词网候选还须获掩码预测支持，且相似度至少 0.89。'}未通过时保留原词。</p>:<p>排序分为 BERT 词段余弦相似度，加词频差（限制在 ±2）乘 0.055，再给可用小学词组成的候选加 0.12。相似度低于 0.50 的候选不采用。词频使用 Zipf 标度。</p>}
     <b>3　句法规则</b>
     <div>词汇替换后　{lexical}</div><div>{rule}</div>
     <small>LTP 划分的词和报告评分分词可能不同。古诗、古文的词性及句法可能误判。</small>
    </div>
   </details>
 </div>
}
const two=x=>String(x).padStart(2,'0')
const textOf=row=>row.parts.map(x=>x[0]).join('')
function readParams(){
 const p=new URLSearchParams(window.location.search)
 return {arms:p.get('arms')||'',scope:p.get('scope')||'',version:p.get('version')||'',title:p.get('title')||'',q:p.get('q')||'',failed:p.get('failed')==='1'?'1':''}
}
const methods={B:'DeepSeek Flash',C:'4B 基模',D:'人工词典',E:'继续 SFT',F:'SFT + DPO',G:'SFT + GRPO',H:'传统 NLP + BERT',I:'Qwen 候选 + BERT',J:'词表提示 + 8B 复核',K:'按需补词'}
const allCodes=Object.keys(methods).join('')
const compareMean=values=>(Math.round(values.reduce((n,v)=>n+Math.round(v*10),0)*10/values.length)/100).toFixed(2)
function FullSummary({groups,visible,update}){
 const select=arms=>update({arms:arms===allCodes?'':arms})
 const total=groups.reduce((n,g)=>n+Object.keys(g.ref).length,0)
 return <section className="rp-eval rp-full">
  <div className="rp-note"><b>100 句 · 10 种方案</b>　原有 36 句，新增 64 句。勾选要逐句对比的方案，原文始终保留。汇总跟随下方样本筛选。</div>
  <div className="rp-presets">{[['全部方案',allCodes],['整句改写','BCEFG'],['训练方式','CEFG'],['查词与规则','DHIJK'],['词典与按需补词','DK']].map(([name,set])=><button key={name} aria-pressed={visible===set} onClick={()=>select(set)}>{name}</button>)}<b>当前 {groups.length} 句</b></div>
  <div className="rp-evaltable"><table aria-label="同题比较"><thead><tr><th>逐句展示</th><th>不合格</th><th>原文未改</th><th>改动且合格</th><th>合格命中 / 目标</th><th>平均词库覆盖</th><th>合格均分</th></tr></thead>
   <tbody>{Object.entries(methods).map(([c,name],j)=>{
     const rows=groups.map(g=>g.rows[j+1]),ok=rows.filter(r=>!r.review.failed)
     const on=visible.includes(c)
     return <tr key={c}><th><label><input type="checkbox" aria-label={'展示 '+c} checked={on} disabled={on&&visible.length===1} onChange={()=>select([...allCodes].filter(k=>k===c?!on:visible.includes(k)).join(''))}/><b>{c}</b> {name}</label></th>
       <td>{rows.length-ok.length}</td><td>{rows.filter(r=>!r.metrics.difference).length}</td><td>{ok.filter(r=>r.metrics.difference).length}</td>
       <td>{ok.reduce((n,r)=>n+r.matched.length,0)} / {total}</td><td>{rows.length?compareMean(rows.map(r=>r.metrics.coverage))+'%':'—'}</td><td>{ok.length?compareMean(ok.map(r=>r.review.total)):'—'}</td></tr>
   })}</tbody></table></div>
   <div className="rp-note">初评后沿用 108 版相同原句及改写的已核实错误，并复核本轮部分事实偏差。未逐句人工核验。不合格句保留在目标分母中，命中计零。均分只含合格句，请同时看不合格数。原文未改忽略标点和空格。改动且合格并不保证更易读。</div>
   <details id="architecture"><summary>本轮方法与数据来源</summary><div className="rp-note">B 按篇改写并自检。C、E、F、G 共用原句及相邻句，加载 108 版对应权重，逐句重新生成。H、I、J 重新运行分词、候选和规则，关闭中文词网。D、K 沿用 109 版相同原句的实测结果。各组均不向生成模型提供目标答案。评审使用 DeepSeek Flash，只提供文本，B 与评审模型同源，可能存在偏好。<br/><a href="/report?version=108">108 · 原 36 句</a>　<a href="/report?version=109">109 · 查词对照</a></div></details>
 </section>
}
function EvalSummary({stats}){
 return <section className="rp-eval">
   <div className="rp-note"><b>100 句同题对照</b>　沿用 108 版的 36 句，新增 64 句。D 和 K 共用分词、词表及排序规则，只把每个词位的首选放回原句。K 在人工词典没有合适候选时才用本地 Qwen 补词。两组均不查中文词网。</div>
   <div className="rp-evaltable"><table><thead><tr><th>范围</th><th>句数</th><th>D 命中</th><th>K 命中</th><th>D → K 平均词库覆盖率</th><th>调用 Qwen</th></tr></thead>
   <tbody>{['全部','新增','原有','新闻','古文','古诗'].map(k=>{
     const s=stats[k]
     return <tr key={k}><th>{k}</th><td>{s.size}</td><td>{s.D.hits}/{s.total}</td><td>{s.K.hits}/{s.total}</td><td>{s.D.coverage.toFixed(2)}% → {s.K.coverage.toFixed(2)}%</td><td>{s.calls} 句</td></tr>
   })}</tbody></table></div>
   <div className="rp-note">目标命中按预设表达做字面匹配，其他合理说法可能漏计。{stats.全部.notes} 句有复核提示，提示不改变原始计数。未标注的句子也可能有误。<a href="/report?version=108">查看原 36 句多模型对照</a>　<a href="/report?version=110">查看 100 句全方案对照</a></div>
 </section>
}
function Line({full,row,n,controlled,focus,calibration,reference}){
 const {code,parts,metrics:m,review:v}=row
 return <div className={'rp-line rp-'+code+(v?.failed?' rp-failed':'')}>
  <div className="rp-label"><b className="rp-code">{code}{n}</b>
   <div>{labels[code][0]}{labels[code][1]&&<small>{controlled&&code==='E'?'继续 SFT · 优选答案':controlled&&code==='F'?'SFT + DPO · 同源偏好对':code==='G'&&row.replacements?'SFT + GRPO · 难词替换奖励'+(focus?' · 专项语料':'')+(calibration?' · 语义校准':''):labels[code][1]}</small>}</div>
   {m&&<div className="rp-result">
    {row.note&&<span className="rp-flag">需复核</span>}
    {!v&&['H','I','J'].includes(code)&&<span className="rp-unjudged">语义未评</span>}
    {v?.failed?<strong className="rp-bad">不合格</strong>:v&&<strong className="rp-total">综合 {v.total.toFixed(1)} 分</strong>}
    <strong className="rp-score">{full||v?.targets||['D','K','H','I','J'].includes(code)?'词库覆盖':'用词'} {m.coverage.toFixed(1)}{full||v?.targets||['D','K','H','I','J'].includes(code)?'%':' 分'}</strong>
   </div>}
  </div>
  {!full&&row.control&&<div className="rp-hprev rp-jprev"><b>未给词表</b><span>{textOf(row.control)}</span><small>{textOf(row.control)===textOf(row)?'两句相同':'正文有变化'}</small></div>}
  {row.prior&&<div className="rp-hprev"><b>105</b><span>{row.prior.output}</span><small>词库外 {row.prior.metrics.total-row.prior.metrics.inside} 词次</small></div>}
  {!full&&row.control&&<div className="rp-hcurrent">{row.trace.steps.some(r=>r.primary.length||r.phrases.length)?'生成前提供词表':'本句无匹配提示，沿用原候选'}</div>}
  {row.prior&&<div className="rp-hcurrent">本次新闻简化</div>}
  <div className="rp-content">{parts.map(([text,out],i)=>out?<mark key={i}>{text}</mark>:text)}</div>
  {['H','I','J'].includes(code)&&row.trace&&<HTrace trace={row.trace} local={code!=='H'}/>}
  {row.note&&<div className="rp-auditnote">{row.note}</div>}
  {reference&&code==='A'&&<div className="rp-metric">目标词　{Object.keys(reference).join('、')}</div>}
  {row.matched&&<div className="rp-hit">目标命中 {v?.failed?0:row.matched.length}/{Object.keys(reference).length}{v?.failed?'（语义不合格，不计命中）':''}　{!v?.failed&&row.matched.map(([w,c])=>w+' → '+c).join('、')}
   {code==='K'&&<span>　·　{row.calls?'调用 Qwen 补查 '+row.generated+' 个词位':'未调用 Qwen'}</span>}
   <details><summary>查看替换与预设表达</summary>
    {row.swaps&&<div>实际替换　{row.swaps.map(([w,c])=>w+' → '+c).join('、')||'原文未变'}</div>}
    {Object.entries(reference).map(([w,opts])=><div key={w}>预设　{w} → {opts.join(' / ')}</div>)}
    {row.steps?.map(r=><div key={r.start}>{r.old} · {r.origin}　{r.choices.map(c=>c.word+' ('+c.score.toFixed(3)+')').join('、')||'无合适候选'}</div>)}
   </details>
  </div>}
  {row.audit&&<div className="rp-metric">{row.audit}　·　忠实度初评 {row.initial.faith}/4 → {v.faith}/4</div>}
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
 const {title,q,failed,version,scope,arms}=params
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
   rows:g.rows.map(r=>['A','H','I','J'].includes(r.code)?r:{...r,review:rubric[r.code+g.id]})
 }))},[original,precise,rubric])
 const [error,setError]=useState(false),[tick,retry]=useState(0)
 function update(change){
   const next={...params,version:version||loaded?.version||'',...change}
   const p=new URLSearchParams(Object.entries(next).filter(([,v])=>v))
   window.history.replaceState(null,'',p.toString()?'/report?'+p.toString():'/report')
   setParams(next)
   if(window.scrollY>(document.querySelector('.rp-filters')?.offsetHeight||0))window.scrollTo(0,0)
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
     if(!cancel.signal.aborted){
       if(loaded&&(loaded.config?.comparison?.layout||loaded.config?.demand_report?.layout)!==(body.config?.comparison?.layout||body.config?.demand_report?.layout)){
         update({version:body.version,title:'',q:'',scope:'',failed:'',arms:''})
       }
       setLoaded(body)
     }
   }).catch(()=>{if(!cancel.signal.aborted)setError(true)})
   return ()=>cancel.abort()
 },[tick,version])
 const ready=!error&&!!data
 const titles=useMemo(()=>[...new Set(data?.groups.map(g=>g.title))],[data])
 const full=data?.config?.comparison
 const evaluation=full||data?.config?.demand_report
 const visible=full?([...allCodes].filter(c=>arms.includes(c)).join('')||allCodes):''
 const include=r=>!full||r.code==='A'||visible.includes(r.code)
 const grpo=data?.config?.models?.grpo
 const news=data?.groups.flatMap(g=>g.rows.filter(r=>r.code==='H'&&r.prior))||[]
 const js=data?.config?.models?.nlp_j?.stats
 const localI=data?.config?.models?.nlp_i
 const iRows=localI?data.groups.map(g=>g.rows.find(r=>r.code==='I')):[]
 const iNews=iRows.filter(r=>r.trace.engine==='news')
 const hasH=!!data?.config?.models?.nlp_h
 const focus=grpo?.focus,calibration=grpo?.calibration
 const [prior,current]=data?.config?.replacement_audit?.results||[]
 const reviews=data?.groups.flatMap(g=>g.rows.map(r=>r.review).filter(Boolean))||[]
 const hits=useMemo(()=>{
  const term=q.trim().toLowerCase(),number=/^([abcdefghijk])(\d+)$/i.exec(term)
  return (data?.groups||[]).filter(g=>(!evaluation||!scope||g.kind===scope||(scope==='新增'&&g.id>36)||(scope==='原有'&&g.id<=36)||(scope==='复核'&&g.rows.some(r=>include(r)&&r.note))||(scope==='补词'&&g.rows.find(r=>r.code==='K')?.calls))&&(!failed||g.rows.some(r=>include(r)&&r.review?.failed))&&(!title||g.title===title)&&(!term||
   (number?g.id===Number(number[2])&&g.rows.some(r=>include(r)&&r.code===number[1].toUpperCase()):g.title.includes(term)||g.author.includes(term)||g.rows.some(r=>include(r)&&textOf(r).toLowerCase().includes(term)))))
 },[data,q,title,failed,scope,evaluation,visible])
 return <main id="top" className="rp">
  <div className="rp-top"><a href="/">← 新闻简化工作台</a><span>逐句测试报告</span></div>
  <div className="rp-head">
   <h1>{full?'中文简化 · 全方案':evaluation?'中文简化 · 按需查词':hasH?'中文简化':'Qwen3.5-4B'} 逐句测试报告</h1>
   <div className="rp-tools">
   <a href="#architecture">架构与方法 ↓</a>{full?<a href="/words">按需查词 ↗</a>:<a href="/api/report/source.pdf" target="_blank" rel="noreferrer">查看原 PDF ↗</a>}</div>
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
   {full?<FullSummary groups={hits} visible={visible} update={update}/>:evaluation&&<EvalSummary stats={evaluation.stats}/>}
   {ready&&data.config&&!evaluation&&<details className="rp-config"><summary>{grpo?'E 组继续训练 GRPO':'同条件对照'} · 训练 {data.config.models.sft.train} 对 · 验证 {data.config.models.sft.valid} 对 · 测试 {data.groups.length} 句</summary>
     <div className="rp-note">E 和 F 从同一份蒸馏权重出发。E 继续学习优选答案，F 比较优选与淘汰答案。两组学习率 {data.config.models.sft.lr}，批量 {data.config.models.sft.batch}，随机种子 {data.config.models.sft.seed}。</div>
     <div className="rp-note">{focus?`G 数据 ${data.config.data_sha.slice(0,12)}　·　E、F 数据 ${data.config.models.sft.data_sha.slice(0,12)}`:`数据 ${data.config.data_sha.slice(0,12)}`}　·　E 权重 {data.config.models.sft.adapter_sha.slice(0,12)}　·　F 权重 {data.config.models.dpo.adapter_sha.slice(0,12)}</div>
     {grpo&&<div className="rp-note">G 在本页 E 权重上追加一轮 GRPO。每句采样 {grpo.group} 个答案，组内比较奖励，共更新 {grpo.updates} 次，学习率 {grpo.lr}，KL 系数 {grpo.beta}。训练奖励参考 DeepSeek Flash 的事实和可读性评判、词库外词数及冗余长度。G 权重 {grpo.adapter_sha.slice(0,12)}。G 比 E、F 多一轮训练。</div>}
    </details>}
   <div className="rp-note"><mark>黄色</mark> 表示小学词库外的词，包含初中词和未收录词。</div>
   {rubric&&<div className="rp-mode"><b>{precise?'事实与简化评分':'原评分'}</b>
     <button type="button" onClick={()=>setClassic(!classic)}>{precise?'查看原评分':'返回事实与简化评分'}</button>
     {precise&&<div>先核对原意，再检查目标词是否换成通俗说法。词库覆盖率仅作参考，原文不打分。</div>}
   </div>}
   {reviews.length>0&&<div className="rp-note rp-overview">{full?'DeepSeek Flash 初评，已核实的语义错误按原句和输出统一复核。':hasH?'原模型沿用既有评分。标注“语义未评”的行只统计词汇和差异，不计入下方评分。':'DeepSeek Flash 初评，Codex 复核语义。'}共 {reviews.length} 条改写，<b>{reviews.filter(v=>v.failed).length} 条不合格</b>。语义错误时不计综合分。</div>}
   {grpo&&<div className="rp-note rp-compare">36 句中不合格的条数　{['E','F','G'].map((code,i)=><span key={code}>{['E · SFT','F · SFT + DPO','G · SFT + GRPO'][i]} <b>{data.groups.filter(g=>g.rows.some(r=>r.code===code&&r.review?.failed)).length}</b>　</span>)}</div>}
   {js&&<div className="rp-note rp-hintro rp-jintro">
    <b>J 组 · 生成前提供小学词表，有帮助吗？</b>
    <div>{js.positions} 个词位中，{js.hinted} 个有词表提示。其余复用原候选。两次都合并人工词典、中文词网和 4B 候选，采用相同的 8B 检查、BERT 排序与句法规则。</div>
    <div>未给提示 → 提供词表　4B 候选中能用小学词组成的比例　{js.plain.simple}/{js.plain.words}（{(100*js.plain.simple/Math.max(js.plain.words,1)).toFixed(1)}%） → {js.guided.simple}/{js.guided.words}（{(100*js.guided.simple/Math.max(js.guided.words,1)).toFixed(1)}%）</div>
    <div>只看这 {js.hinted} 个词位，4B 至少给出一个可用小学词组成且通过 8B 检查的候选　{js.plain.positions} → {js.guided.positions} 个词位。</div>
    <div>36 句中有 {js.changed} 句随提示改变。逐句平均小学词覆盖率　{js.scores.control.all.coverage.toFixed(2)}% → {js.scores.J.all.coverage.toFixed(2)}%　·　预设目标命中　{js.scores.control.all.hit} → {js.scores.J.all.hit} / {js.scores.J.all.total}</div>
    <div>每条 J 行先展示未给提示的正文。命中按示例词匹配，8B 判断仅供参考，整句语义未人工评分。</div>
   </div>}
   {localI&&<div className="rp-note rp-hintro rp-iintro">
    <b>I 组 · 本地 Qwen3.5-4B 提供候选，程序执行替换</b>
    <div>沿用 106 版的分词和句法分析。共查 {localI.cache_count} 个词位，得到 {localI.candidate_count} 个候选。{localI.extra_count} 个补查词位只展示，其他候选经规则检查和 BERT 排序后，实际替换 {iRows.flatMap(r=>r.trace.steps).filter(s=>s.chosen).length} 处。</div>
    <div>新闻 {iNews.length} 句　H → I 平均小学词覆盖率 {meanCover(news)}% → {meanCover(iNews)}%　·　词库外词次 {outsideCount(news)} → {outsideCount(iNews)}</div>
    <div>点击 I 行的「查看词性、句法和 BERT 候选」可核对词义和筛选依据。词库覆盖率不能衡量语义是否正确。</div>
   </div>}
   {news.length>0?<div className="rp-note rp-hintro rp-newsintro">
    <b>H 组 · 新闻简化　105 → {localI?106:data.version}</b>
    <div>H 组仅重算 {news.length} 句新闻。沿用 105 的古诗、古文和各模型对照。新闻用 LTP、中文开放词网、BERT 掩码预测和句法规则，不调用生成式模型。</div>
    <div>逐句平均小学词覆盖率 {meanCover(news.map(r=>r.prior))}% → {meanCover(news)}%　·　词库外词次 {outsideCount(news.map(r=>r.prior))} → {outsideCount(news)}　·　句式调整 {news.filter(r=>!/^N[09]/.test(r.trace.rule)).length} 句</div>
    <div>每条新闻的 H 行同时显示两版正文。覆盖率会受分词影响，语义与读者理解尚未评测。</div>
   </div>:hasH&&<div className="rp-note rp-hintro"><b>H 组 · 可解释简化</b>　LTP 分析词性和句法，小型人工替换词典提供候选，中文 BERT、词频和小学词库共同排序。点击每条 H 行可查看依据。不调用 DeepSeek 或 Qwen。<div>36 句中，正文有变化 {data.groups.filter(g=>g.rows.find(r=>r.code==='H').metrics.difference>0).length} 句，命中句法改写规则 {data.groups.filter(g=>!g.rows.find(r=>r.code==='H').trace.rule.startsWith('S0')).length} 句。</div></div>}
   {prior&&current&&<div className="rp-replacement">
    <b>G 组对比　版本 {focus?.baseline??101} → {hasH?'原 G 组（沿用）':'本次实验'}</b>
    {focus&&<div className="rp-corpus">{calibration?(hasH?'104 校准 G 组评分器，沿用语料，含':'本次只校准 G 组训练用的语义评分器。沿用上一版语料，含'):'本次只更换 G 组训练语料。'}{grpo.train-focus.classic} 句模拟短讯、{focus.classic} 句仿古练习，覆盖 {focus.unique} 个不同难词。验证集、测试集和奖励公式不变。</div>}
    {calibration&&<Calibration report={calibration}/>}
    {calibration&&<b>模型输出测试 · {data.groups.length} 句</b>}
    <div>有效替换 {prior.swaps} → {current.swaps} 处　·　有替换的句子 {prior.changed} → {current.changed} 句　·　原文字词未变 {prior.copies} → {current.copies} 句　·　语义不合格 {prior.failed} → {current.failed} 句</div>
    <small>同一批 {data.groups.length} 句经 DeepSeek Flash 对齐、Codex 复核。每句同一难词只计一次，语义不合格不计替换。训练时替换奖励最高加 {grpo.replacement_bonus}，不计入网页综合分。</small>
   </div>}
   <details><summary>评分说明</summary><div className="rp-note">A 为原文，不打分。{reviews.length>0&&<>忠实度 4 为忠实，3 为细节偏差，0–2 为关键遗漏、事实改变、串句或无关，判为不合格。综合分由忠实度 45%、词汇简单度 25%、自然度 20%、简洁度 10% 加权，各项先换算成百分制。词汇基础分用 1 减去改写中词库外词数与原句词数的比值，乘 100，最低 0 分，原句不足 6 词按 6 词算。{(precise||full)?'词汇简单度取基础分和通俗表达命中率的平均值。每句预设目标及等价说法，同一目标只计一次，未收录的同义表达可能漏计。通俗表达与 G 组严格按词库核实的替换分开统计。新增词库外词按原句和改写的分词差额列出，可能含专名。':'词汇简单度等于基础分。'}加入简单词不能提高这项分数。模型评审可能误判。</>}小学词库覆盖率按改写中的词次计算。词库含 11,677 个词，来源为《义务教育常用词表（草案）》一至三级。原文差异度按忽略标点、空格后的字符编辑距离除以较长句的长度计算。古诗、专名可能分词不准，用词分不能衡量原意是否保留。</div></details>
  </div>
  <nav className="rp-filters" aria-label="筛选报告">
   {evaluation&&<select aria-label="评测范围" value={scope} onChange={e=>update({scope:e.target.value,title:'',q:''})}>
     <option value="">全部范围</option>{['新增','原有','新闻','古文','古诗','复核','补词'].map(v=><option value={v} key={v}>{v==='复核'?'需复核':v==='补词'?'K 调用 Qwen':v}</option>)}
   </select>}
   <select aria-label="选择篇目" value={title} onChange={e=>update({title:e.target.value})}>
    <option value="">全部篇目</option>{titles.map(t=><option key={t}>{t}</option>)}
   </select>
   <input type="search" aria-label="搜索正文或编号" placeholder={evaluation?'搜索正文或编号，如 K49':'搜索正文或编号，如 E1'} value={q} onChange={e=>update({q:e.target.value})}/>
   {reviews.length>0&&<button className="rp-only" aria-pressed={!!failed} onClick={()=>update({failed:failed?'':'1'})}>只看不合格</button>}
   <button onClick={()=>update({q:'',title:'',failed:'',scope:'',arms:''})}>重置</button>
   {ready&&<output>{hits.length} 组 · 每组 {data.groups[0].rows.filter(include).length} 行</output>}
  </nav>
  {error?<div className="rp-card rp-empty" role="alert">报告读取失败。<a href="/report">返回默认版本</a>　<button onClick={()=>retry(x=>x+1)}>重试</button></div>:
   !ready?<div className="rp-empty" role="status">正在读取报告…</div>:<>
    {!hits.length&&<div className="rp-card rp-empty">未找到匹配的句子。请更换关键词或重置筛选。</div>}
    {hits.map(g=><article key={g.id} className="rp-card" data-id={g.id}>
      <h2>{g.kind&&<span>{g.id>36?'新增 · ':''}{g.kind}　</span>}{g.title}{g.author?' · '+g.author:''}<small>第 {g.line} / {g.count} 句　·　总序号 {two(g.id)}</small></h2>
      {g.rows.filter(include).map(row=><Line full={!!full} key={row.code} n={g.id} row={row} reference={g.ref} focus={focus} calibration={calibration} controlled={!!data.config}/>)}
    </article>)}
    {!full&&<Appendix items={data.appendix} hasDpo={!data.config&&data.groups[0].rows.some(r=>r.code==='F')}/>}
   </>}
 </main>
}
