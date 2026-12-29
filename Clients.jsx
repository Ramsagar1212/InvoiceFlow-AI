import React,{useState,useEffect,useRef} from 'react'

async function request(path='',method='GET',profile){
 const r=await fetch('/clients'+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(profile)})
 const data=await r.json()
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Check the business details.')
 return data
}

export function Clients({children}){
 const [clients,set]=useState([]),[id,select]=useState(null),[error,warn]=useState('')
 function choose(key){
  select(key)
  sessionStorage.setItem('business',String(key))
 }
 async function load(key){
  const list=await request()
  set(list)
  choose(list.find(c=>!c.archived&&c.id===key)?.id??list[0].id)
 }
 useEffect(()=>{load(Number(sessionStorage.getItem('business'))).catch(e=>warn(e.message))},[])
 const business=clients.find(c=>c.id===id)
 if(!business)return <main><p role="status">{error||'Opening businesses…'}</p></main>
 return children({clients,business,choose,load})
}

export function Switcher({clients,business,choose,load,locked}){
 const dialog=useRef()
 const [mode,change]=useState(''),[error,warn]=useState(''),[pending,wait]=useState(false)
 const active=clients.filter(c=>!c.archived), archived=clients.filter(c=>c.archived)
 useEffect(()=>{if(mode)dialog.current.showModal()},[mode])
 function open(action){
  warn('')
  change(action)
 }
 async function submit(action,preferred){
  wait(true)
  warn('')
  try{
   const result=await action()
   await load(preferred??result.id)
   dialog.current?.close()
  }catch(e){warn(e.message)}
  finally{wait(false)}
 }
 function save(e){
  e.preventDefault()
  const body=Object.fromEntries(new FormData(e.currentTarget))
  submit(()=>mode==='Add'?request('','POST',body):request('/'+business.id,'PUT',body))
 }
 function archive(c){
  if(!c.archived&&!confirm('Archive '+c.name+'? Its invoices will be kept for later restoration.'))return
  submit(()=>request('/'+c.id+'/archive?archived='+!c.archived,'PUT'))
 }
 return <>
 <div className="row switcher">
 <label>Active business
 <select disabled={locked} value={business.id} onChange={e=>choose(Number(e.target.value))}>
 {active.map(c=><option key={c.id} value={c.id}>{c.name}{c.gstin?' · '+c.gstin:''}</option>)}
 </select></label>
 <div><button disabled={locked} className="light" onClick={()=>open('Edit')}>Manage businesses</button>
 <button disabled={locked} onClick={()=>open('Add')}>+ Add business</button></div>
 </div>
 {locked&&<small>Finish importing and save or remove all drafts before switching businesses.</small>}
 <dialog ref={dialog} aria-labelledby="profile-title" onCancel={e=>{if(pending)e.preventDefault()}} onClose={()=>change('')}>
 {mode&&<><form onSubmit={save}>
 <h2 id="profile-title">{mode} business</h2>
 <label>Business name<input required maxLength={100} name="name" defaultValue={mode==='Edit'?business.name:''}/></label>
 <label>Business GSTIN (optional)<input maxLength={15} name="gstin" defaultValue={mode==='Edit'?business.gstin:''}/></label>
 <p>{mode==='Add'?'The new business starts with an empty history.':'Changes apply to all reports for this business.'}</p>
 <button disabled={pending}>{mode==='Add'?'Create business':'Save changes'}</button>
 <button type="button" className="light" disabled={pending} onClick={()=>dialog.current.close()}>Cancel</button>
 </form>
 {mode==='Edit'&&<>
 {active.length>1&&<button className="light" disabled={pending} onClick={()=>archive(business)}>Archive active business</button>}
 {!!archived.length&&<h2>Archived businesses</h2>}
 {archived.map(c=><div className="row" key={c.id}>{c.name}<button className="light" disabled={pending} onClick={()=>archive(c)}>Restore</button></div>)}
 </>}
 <div role="alert"><strong>{error}</strong></div></>}
 </dialog></>
}
