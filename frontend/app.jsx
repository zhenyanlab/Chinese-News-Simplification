import React,{useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Report} from './report'
import {Words} from './words'
const verdict={pending:'待复核',accepted:'人工通过',rejected:'退回'}
const example='小明表示，目前还没有收到学校的通知。'
async function api(path,body,method='POST'){
  const res=await fetch('/api/'+path,body?{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
  const data=await res.json().catch(()=>({detail:'响应异常，请刷新后重试。'}))
  if(!res.ok)throw Error(data.detail||'服务暂时不可用。')
  return data
}
function Inspection({item}){
 const {facts,checks,metrics,revisions}=item
 if(!checks)return null
 return <details className="inspection">
   <summary>查看 B 的事实与检查结果{revisions>0?'　·　已重写':''}</summary>
   <div className="checks">
     {Object.entries({rules:'数据与专名',meaning:'原意',reading:'可读性'}).map(([key,label])=>
       <span key={key} className={checks[key].length?'warn':''}>{label}　{checks[key].length?'需修改':'未发现问题'}</span>)}
   </div>
   <small>改写共 {metrics.sentences} 句，最长一句 {metrics.longest} 个字（不计标点和空格）。</small>
   <div className="facts">从原句提取的事实</div>
   <ul>{facts.map((fact,i)=><li key={i}>{fact}</li>)}</ul>
 </details>
}
function Result({row,review,busy}){
 const blocked=row.status==='blocked', current=row.student?.layout==='abce'
 return <>
   <header>
     <div className="tag">逐句对照　·　{row.rows.length} 组　·　{blocked?'需要修改':verdict[row.verdict]}</div>
     <h1>{row.title||'中文新闻简化'}</h1>
     <div className="meta">A 原文　 B DeepSeek Flash　{current?'C Qwen3.5-4B 未微调　 E Qwen3.5-4B 输出蒸馏　':row.student&&<>C {row.student.name}（历史记录）　</>} [ ] 标出专名　{row.url&&<a href={row.url} target="_blank" rel="noreferrer">查看来源 ↗</a>}</div>
     {row.pipeline===2&&<small>B 已提取事实并检查原意和可读性　·　{row.rows.filter(r=>r.revisions).length} 组自动重写</small>}
     {row.student&&<div className="meta">{current?'C、E 均':'C '}独立读取原文，仅作规则检查。人工复核针对 B。</div>}
   </header>
   <div className="paper">
     {row.rows.map(item=>{const {id,a,b,issues}=item;return <article key={id}>
       <p className="a"><b>A{id}</b><span>{a}</span></p>
       <p className="b"><b>B{id}</b><span>{b}</span></p>
       {item.c&&<p className="c"><b>C{id}</b><span>{item.c}</span></p>}
       {item.e&&<p className="e"><b>E{id}</b><span>{item.e}</span></p>}
       {item.e_issues?.length>0&&<div className="warn">E　{item.e_issues.join(' · ')}</div>}
       {issues.length>0&&<div className="warn">B　{issues.join(' · ')}</div>}
       {item.c_issues?.length>0&&<div className="warn">C　{item.c_issues.join(' · ')}</div>}
       <Inspection item={item}/>
     </article>})}
   </div>
   <div className="actions">
     {Object.entries(verdict).map(([v,title])=><button key={v} disabled={busy||v===row.verdict||(blocked&&v==='accepted')} onClick={()=>review(v)}>{title}</button>)}
   </div>
 </>
}
function App(){
 const [compare,setCompare]=useState(true)
 const [text,T]=useState(''),[names,N]=useState(''),[busy,B]=useState(''),[error,E]=useState(''),[scan,S]=useState(null),[row,R]=useState(null),[rows,H]=useState([])
 function edit(){S(null);R(null);E('')}
 function select(r){edit();R(r);T(r.raw);N(r.names.join('、'))}
 useEffect(()=>{api('news').then(rs=>{H(rs);if(rs.length)select(rs[0])}).catch(()=>E('无法读取历史记录。'))},[])
 async function run(kind,v){
  E('');B(kind)
  try{
   const input={text,names:names.split(/[、,，\n]/).map(x=>x.trim()).filter(Boolean)}
   if(kind==='检查'){R(null);S(await api('check',input));return}
   if(kind==='生成'){S(null);R(null)}
   const r=kind==='生成'?await api('news',{...input,compare,id:crypto.randomUUID().replaceAll('-','')}):
      await api('news/'+row.id,{version:row.version,verdict:v},'PUT')
   select(r);H(await api('news'))
  }catch(e){E(e instanceof TypeError?'连接中断，请刷新核对历史记录。':e.message)}
  finally{B('')}
 }
 return <main>
 <nav>
   <strong>中文新闻简化</strong>
   <a href="/words">按需查词</a>
   <a className="report-link" href="/report" target="_blank" rel="noopener">逐句测试报告 ↗</a>
   <select aria-label="最近记录" value={row?.id||''} disabled={!!busy} onChange={e=>select(rows.find(r=>r.id===e.target.value))}>
     <option disabled value="">最近记录</option>
     {rows.map(r=><option key={r.id} value={r.id}>{r.title||r.raw.slice(0,24)} · {verdict[r.verdict]}</option>)}
   </select>
 </nav>
 <details open={!row}>
   <summary>输入或修改新闻　·　小学六年级阅读</summary>
   <div className="actions"><button disabled={!!busy} onClick={()=>{edit();T(example);N('')}}>填入示例</button>
   <small>{text.length} / 1000</small></div>
   <textarea aria-label="新闻原文" rows="6" disabled={!!busy} value={text} onChange={e=>{edit();T(e.target.value)}} maxLength={1000} placeholder="粘贴中文新闻"/>
   <label>保留专名（可选）<input disabled={!!busy} value={names} onChange={e=>{edit();N(e.target.value)}} placeholder="如 北京大学、李明"/></label>
   <small>原文方括号会转为中文双引号。DeepSeek Flash 先提取事实，再逐句改写，最后分别检查原意和可读性。未使用词表。</small>
   <label className="compare"><input type="checkbox" checked={compare} disabled={!!busy} onChange={e=>setCompare(e.target.checked)}/>同时生成 Qwen3.5-4B 基模原文改写（C）和输出蒸馏版（E）</label>
   <div className="actions"><button className="primary" disabled={!!busy||!text.trim()} onClick={()=>run('生成')}>开始简化</button>
   <button disabled={!!busy||!text.trim()} onClick={()=>run('检查')}>预览分句</button></div>
   {scan&&<ol>{scan.segments.map((s,i)=><li key={i}>{s}</li>)}</ol>}
 </details>
 {busy&&<div role="status">{busy==='生成'?(compare?'正在生成 DeepSeek Flash 与 Qwen3.5-4B 基模和蒸馏对照，请稍候…':'正在提取事实、改写和检查…'):'正在'+busy+'…'}</div>}
 {error&&<div role="alert" className="warn">{error}</div>}
 {row&&<Result row={row} review={v=>run('复核',v)} busy={!!busy}/>}
 </main>
}
createRoot(document.getElementById('app')).render(location.pathname==='/report'?<Report/>:location.pathname==='/words'?<Words/>:<App/>)
