import {Clients,Switcher} from './Clients'
import Dashboard from './Dashboard'
import React,{useState,useRef} from 'react'
import {createRoot} from 'react-dom/client'
const fields=['Vendor','Invoice number','Invoice date','Due date','Supplier GSTIN','GST (₹)','Total (₹)']
function GstReview({row}){
 const id=row.values[4]
 const changed=id!==row.originalId
 let issue=''
 if(!id)issue='Supplier GSTIN is blank.'
 else if(!/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[A-Z0-9]$/.test(id))issue='Check the supplier GSTIN format.'
 else {
  const sum=[...id].reduce((sum,c,i)=>{
    const n=parseInt(c,36)*(i%2?2:1)
    return sum+Math.floor(n/36)+n%36
  },0)
  if(sum%36)issue='GSTIN checksum mismatch.'
 }
 const note=changed?'Check your edit against the original invoice.':row.gstNote
 return <div role="status" style={{background:issue||note?'#fff5dc':'#ebfaf3',padding:'12px 15px',borderRadius:10,marginBottom:15}}>
 {issue?<strong>{issue}</strong>:'Supplier GSTIN checksum passed.'} {note||'Confirm this belongs to the supplier.'}
 {row.retryText&&<details><summary>Compare second OCR reading</summary><pre>{row.retryText}</pre></details>}
 </div>
}
function App(){
 return <Clients>{props=><Workspace key={props.business.id} {...props}/>}</Clients>
}
function Workspace(props){
 const {business}=props
 const path='/clients/'+business.id+'/history'

 const [rows,set]=useState([]), [busy,status]=useState(''), [err,error]=useState(''), picker=useRef()
 const [dashboard,show]=useState(true),[notice,notify]=useState('')
 async function save(row){
  const patch=changes=>set(old=>old.map(x=>x.id===row.id?{...x,...changes}:x))
  notify('')
  patch({saving:true,issue:''})
  try{
   const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({values:row.values})})
   const data=await r.json()
   if(!r.ok)throw Error(data.detail)
   set(old=>old.filter(x=>x.id!==row.id))
   notify('Saved '+row.values[1]+' to history.')
  }catch(e){patch({saving:false,issue:e.message})}
 }
 async function add(files){
  if(busy)return
  if(files.length+rows.length>100)return error('Limit each batch to 100 invoices.')
  error('')
  for(const file of files){
   status('Reading '+file.name+'…')
   try{
    if(file.size>10485760)throw Error('Maximum size is 10 MB.')
    const body=new FormData()
    body.append('file',file)
    const r=await fetch('/extract',{method:'POST',body})
    const data=await r.json()
    if(!r.ok)throw Error(data.detail)
    set(old=>[...old,{...data,originalId:data.values[4],name:file.name,id:crypto.randomUUID()}])
   }catch(e){error(old=>old+' '+file.name+' — '+e.message)}
  }
  status('')
 }
 async function demo(){
  status('Loading sample…')
  try{const r=await fetch('/sample.pdf');await add([new File([await r.blob()],'Sample invoice.pdf')])}
  catch{status('');error('Unable to load sample. Check the local server.')}
 }
 async function download(e){
  e.preventDefault()
  try{
   const r=await fetch('/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(rows.map(x=>x.values))})
   if(!r.ok)throw Error('Check currency fields before exporting.')
   const a=document.createElement('a')
   a.href=URL.createObjectURL(await r.blob());a.download='InvoiceFlow-'+business.id+'-drafts.xlsx';a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }catch(e){error(e.message)}
 }
 return <><header><nav><b><svg width="34" height="34" viewBox="0 0 34 34"><rect width="34" height="34" rx="9" fill="#096852"/><path d="M9 10h17M9 17h12M9 24h7" stroke="#ccfce4" strokeWidth="3.5"/></svg>InvoiceFlow AI</b><div><button disabled={rows.some(r=>r.saving)} className={dashboard?'':'light'} onClick={()=>show(true)}>Dashboard</button>
 <button className={dashboard?'light':''} onClick={()=>show(false)}>Import invoices {rows.length?'('+rows.length+')':''}</button></div><i>● Local only</i></nav></header>
 <main><Switcher {...props} locked={!!busy||rows.length>0}/>{dashboard&&<Dashboard path={path} open={()=>show(false)}/>}<div hidden={dashboard}><h1>Invoices to Excel</h1><p>Extract invoice details, review each invoice and save it to history or download the batch.</p>
 <section onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();add([...e.dataTransfer.files])}}>
 <svg width="62" height="62" viewBox="0 0 64 64" fill="none" stroke="#096852" strokeWidth="2.5" strokeLinejoin="round"><circle cx="32" cy="32" r="32" fill="#def6eb" stroke="none"/><path d="M32 39V16m-9 9 9-9 9 9M16 35v10q0 3 3 3h26q3 0 3-3V35"/></svg>
 <h2>Drop invoices here</h2><p>PDF, PNG or JPG · One invoice per file · Up to 10 MB and 5 pages each</p>
 <input hidden style={{display:'none'}} multiple type="file" accept=".pdf,.jpg,.jpeg,.png" ref={picker} onChange={e=>{add([...e.target.files]);e.target.value=''}}/>
 <button disabled={!!busy} onClick={()=>picker.current.click()}>Choose files</button>
 <button className="light" disabled={!!busy} onClick={demo}>Try sample invoice</button>
 </section><div role="status">{busy||notice}</div><strong role="alert">{err}</strong>
 <form onSubmit={download}>{rows.length>0&&<><div className="row"><h2>Review invoices ({rows.length})</h2><button disabled={!!busy}>Download Excel ↓</button></div>
 <p>Verify every field against the original. Amber fields need attention. Blank values export as empty cells. Use YYYY-MM-DD dates.</p></>}
 {rows.map(row=><article key={row.id}><div className="row"><h2>{row.name} <i>{row.mode}</i></h2><button type="button" disabled={row.saving} className="light" onClick={()=>set(old=>old.filter(x=>x!==row))}>Remove</button></div>
 <div className="grid">{fields.map((f,j)=><label key={f}>{f}<input disabled={row.saving} value={row.values[j]} placeholder="Check original" pattern={j>=5?'[0-9]{1,12}([.][0-9]{1,2})?':j===4?'[A-Za-z0-9]{15}':j===2||j===3?'[0-9]{4}-[0-9]{2}-[0-9]{2}':undefined} onChange={e=>{const v=j===4?e.target.value.toUpperCase().replace(/[ -]/g,''):e.target.value;set(old=>old.map(x=>x===row?{...x,values:x.values.map((a,k)=>k===j?v:a)}:x))}}/></label>)}</div>
 <GstReview row={row}/>
 <details><summary>View extracted text</summary><pre>{row.text}</pre></details>
 <button type="button" disabled={row.saving} onClick={()=>save(row)}>{row.saving?'Saving…':'Save to history · '+business.name}</button>
 <strong role="alert">{row.issue}</strong></article>)}</form>
 </div><footer><small>English · INR · Files are processed on this laptop. Refresh clears unsaved reviews. Saved history stays on disk.</small><a href="/sample.pdf" download>Sample PDF</a></footer></main></>
}
createRoot(document.querySelector('#root')).render(<App/>)
