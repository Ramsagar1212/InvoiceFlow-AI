import React,{useState,useEffect} from 'react'

const initial={q:'',vendor:'',start:'',end:'',review:false}
const format=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'})
const money=n=>n==null?'Missing':format.format(n/100)

function Breakdown({title,items}){
 const peak=items.reduce((n,x)=>Math.max(n,x.total),1)
 return <article><h2>{title}</h2><div className="scroll">
 {items.map(x=><div className="breakdown" key={x.label}>
 <div className="row"><b>{x.label}</b><b>{money(x.total)}</b></div>
 <div className="track"><div style={{width:100*x.total/peak+'%'}}/></div>
 <small>{x.count} invoice{x.count!==1?'s':''} · Known GST {money(x.gst)}
 {!!x.missing&&' · Missing GST '+x.missing}{!!x.no_id&&' · Missing GSTIN '+x.no_id}</small>
 </div>)}</div></article>
}

export default function Dashboard({open}){
 const [filters,change]=useState(initial),[result,set]=useState(null),[error,warn]=useState('')
 const [revision,reload]=useState(0)
 const url='/history?'+new URLSearchParams(filters)
 const update=key=>e=>change({...filters,[key]:key==='review'?e.target.checked:e.target.value})
 useEffect(()=>{
  const controller=new AbortController()
  warn('')
  const timer=setTimeout(async()=>{
   try{
    const r=await fetch(url,{signal:controller.signal}), data=await r.json()
    if(!r.ok)throw Error(data.detail)
    if(!controller.signal.aborted)set({...data,url,revision})
   }catch(e){if(!controller.signal.aborted)warn(e.message)}
  },150)
  return ()=>{clearTimeout(timer);controller.abort()}
 },[url,revision])
 async function remove(r){
  if(!confirm('Permanently delete '+r.vendor+' invoice '+r.number+' from local history?'))return
  try{
   const response=await fetch('/history/'+r.id,{method:'DELETE'})
   if(!response.ok&&response.status!==404)throw Error('Could not delete this invoice.')
   reload(n=>n+1)
  }catch(e){warn(e.message)}
 }
 const data=result?.url===url&&result.revision===revision?result:null
 const total=data?.overall[0]
 return <div className="dash">
 <div className="row"><h1>Expense dashboard</h1>
 {total&&<a className="report" href={url+'&xlsx=true'} download>Download report ↓</a>}</div>
 <p>Saved invoices · Gross expenses include tax. Reports use the invoice date.</p>
 <article>
 <div className="filters">
 <label>Search<input type="search" placeholder="Vendor, invoice # or GSTIN" value={filters.q} onChange={update('q')}/></label>
 <label>Vendor<select value={filters.vendor} onChange={update('vendor')}><option value="">All vendors</option>
 {result?.options.map(([key,name])=><option key={key} value={key}>{name}</option>)}</select></label>
 {['start','end'].map(key=><label key={key}>{key==='start'?'From':'Through'}<input type="date" value={filters[key]} onChange={update(key)}/></label>)}
 </div>
 <div className="row"><label><input type="checkbox" checked={filters.review} onChange={update('review')}/> Missing GST or GSTIN only</label>
 <button className="light" onClick={()=>{change(initial);reload(n=>n+1)}}>Reset filters</button></div>
 </article>
 {error?<strong role="alert">{error}</strong>:!data?<p role="status">Loading history…</p>:!total?
 <section>{data.options.length?<h2>No invoices match these filters</h2>:<>
 <h2>Your invoice history is empty</h2><p>Import a file or try the sample. Review the details and select Save to history.</p>
 <button onClick={open}>Import invoices</button></>}</section>:<>
 <div className="metrics">{[['Gross expenses',money(total.total)],['Known GST',money(total.gst)],['Invoices',total.count],['Vendors',data.vendors.length]].map(([label,value])=>
 <article key={label}>{label}<b>{value}</b></article>)}</div>
 <p>Missing GST amounts · {total.missing} &nbsp; Missing supplier GSTINs · {total.no_id}</p>
 <div className="charts"><Breakdown title="Monthly expenses & GST" items={data.months}/><Breakdown title="Spend by vendor" items={data.vendors}/></div>
 <article><h2>Invoice history</h2><div className="scroll"><table>
 <thead><tr>{['Invoice date','Vendor / GSTIN','Invoice #','Due date','GST','Total','Action'].map(t=><th key={t}>{t}</th>)}</tr></thead>
 <tbody>{data.rows.map(r=><tr key={r.id}><td>{r.issued}</td><td>{r.vendor}<br/><small>{r.gstin||'Missing GSTIN'}</small></td>
 <td>{r.number}</td><td>{r.due||'—'}</td><td>{money(r.gst)}</td><td>{money(r.total)}</td>
 <td><button className="light" onClick={()=>remove(r)}>Delete</button></td></tr>)}</tbody></table></div></article>
 </>}
 </div>
}
