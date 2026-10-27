import {useEffect,useState} from 'react'

type Entry={id:string;version:number;deck:string;topic:string;kind:string;strength:string;text:string;origin:string;status:string;updated:string;source:{evidence_status?:string;deck_revision?:number;draft_only?:boolean;valid_until?:string}}
export type MemoryReceipt={id?:string;version?:number;epoch:number;action:string;text?:string;scope?:string;topic?:string}
export type UsedMemory={status:string;entries?:(Omit<Entry,'deck'|'status'>&{scope?:string})[];omitted?:number;overridden?:string[];warning?:string}
type View={status:string;epoch:number;enabled:boolean;deck_enabled:boolean;deck?:{id:string;revision:number;name:string;has_saved:boolean}|null;entries:Entry[]}

export function MemoryUsed({memory,cleared}:{memory?:UsedMemory;cleared?:boolean}){
 if(!memory)return null
 return <details className="source-note"><summary>Memory used ({memory.entries?.length||0})</summary>
  {cleared&&<p>Earlier model context was cleared after a memory or deck change. Visible messages are historical.</p>}
  <p>{memory.status==='disabled'?'Remembered context was disabled for this request.':memory.status==='unavailable'?'Memory unavailable; remembered constraints were not applied.':'Current instructions and current card/deck facts take priority.'}</p>
  {memory.entries?.map(e=><p key={e.id}>{e.text} <small>{e.scope==='deck'?'This deck':'General'} · {e.kind} · {e.origin==='user_confirmed_suggestion'?'User-confirmed suggestion, not a verified fact':'User stated'} · {e.updated}</small></p>)}
  {!!memory.overridden?.length&&<p>Remembered guidance was excluded for this explicit override.</p>}
  {!!memory.omitted&&<p>{memory.omitted} optional memories were not included.</p>}
 </details>
}

export function ProfessorContext({receipt,refreshKey,useMemory,onUseMemory,onChanged,pending=false}:{receipt?:MemoryReceipt;refreshKey?:number;useMemory:boolean;onUseMemory:(value:boolean)=>void;onChanged:()=>void;pending?:boolean}){
 const [view,setView]=useState<View|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
 const [manualOpen,setManualOpen]=useState(false)
 const [scope,setScope]=useState('global'),[topic,setTopic]=useState('playstyle'),[text,setText]=useState(''),[kind,setKind]=useState('preference'),[strength,setStrength]=useState('soft'),[suggestion,setSuggestion]=useState(false),[confirmed,setConfirmed]=useState(false),[editing,setEditing]=useState<Entry|null>(null)
 const [undone,setUndone]=useState<string|null>(null),[expires,setExpires]=useState('')
 const reload=async()=>{try{const r=await fetch('/api/v1/professor/context');if(!r.ok)throw Error();const value=await r.json();setView(value.status?value:null)}catch{setError('Professor context is unavailable. Stored files are preserved.')}}
 useEffect(()=>{void reload()},[refreshKey,receipt?.epoch])
 const mutate=async(command:Record<string,unknown>)=>{
  if(busy||pending)return
  setBusy(true);setError('')
  try{
   const r=await fetch('/api/v1/professor/context',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(command)})
   const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Memory change failed.')
   setView(data.context);setNotice(command.action==='forget'?'Forgotten for future model context. Existing visible messages and independent backups are separate.':command.action==='undo'?'Automatic memory change undone.':'Professor context updated.')
   setEditing(null);setText('');setExpires('');onChanged();return true
  }catch(e){setError(e instanceof Error?e.message:'Memory could not be changed. No success was confirmed.');void reload()}
  finally{setBusy(false)}
 }
 const scoped=(deck:boolean)=>deck?{scope:'deck',deck_id:view?.deck?.id,revision:view?.deck?.revision}:{scope:'global'}
 const manage=(e:Entry,action:string)=>void mutate({action,epoch:view?.epoch,id:e.id,version:e.version,...scoped(!!e.deck)})
 const ready=view?.status==='available'&&!busy&&!pending
 return <section className="professor-context" aria-label="Professor context">
  {receipt?.id&&receipt.action!=='unchanged'&&undone!==`${receipt.id}:${receipt.epoch}`&&<div role="status">{receipt.action==='forget'?'Forgotten for future model context.':`Remembered: ${receipt.text}`} <button disabled={!ready} onClick={()=>void mutate({action:'undo',epoch:receipt.epoch,id:receipt.id,version:receipt.version,...scoped(receipt.scope==='deck')}).then(ok=>{if(ok)setUndone(`${receipt.id}:${receipt.epoch}`)})}>Undo</button></div>}
  <details><summary>Professor context</summary>
   <p>This panel is optional. Tell me your preferences, deck plan or budget in chat; I will ask when scope or confirmation is needed.</p>
   <p>Curated memory is stored locally. Relevant memory is sent with your request to the configured provider. No full chat archive or automatic sync.</p>
   <label><input type="checkbox" checked={useMemory} onChange={e=>onUseMemory(e.target.checked)} disabled={pending}/>Use memory for this chat</label>
   {!view||view.status!=='available'?<p>Memory unavailable; stored files are preserved.</p>:<>
    <label><input type="checkbox" checked={view.enabled} disabled={!ready} onChange={e=>void mutate({action:'enable',epoch:view.epoch,scope:'global',enabled:e.target.checked})}/>Enable remembered context</label>
    {view.deck&&<label><input type="checkbox" checked={view.deck_enabled} disabled={!ready} onChange={e=>void mutate({action:'enable',epoch:view.epoch,...scoped(true),enabled:e.target.checked})}/>Use context for {view.deck.name}{!view.deck.has_saved?' (Draft only)':''}</label>}
    {['global','deck'].map(group=><div key={group}><h3>{group==='global'?'General preferences':'This deck'}</h3>
     {view.entries.filter(e=>e.status==='active'&&(!!e.deck)===(group==='deck')).map(e=><article key={e.id}>
      <p>{e.text}</p><small>{e.kind} · {e.strength} · {e.source.evidence_status||'user_stated'} · {e.updated}{e.source.valid_until?` · Expires ${e.source.valid_until}; expired context is excluded`:''}{e.source.deck_revision!==undefined?` · Recorded at revision ${e.source.deck_revision}; current facts are re-read`:''}</small>
      <button disabled={!ready} onClick={()=>{setEditing(e);setManualOpen(true);setScope(e.deck?'deck':'global');setTopic(e.topic);setText(e.text);setKind(e.kind);setStrength(e.strength);setSuggestion(e.origin==='user_confirmed_suggestion');setConfirmed(false);setExpires(e.source.valid_until?new Date(new Date(e.source.valid_until).getTime()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16):'')}}>Edit memory</button>
      <button disabled={!ready} onClick={()=>manage(e,'forget')}>Forget memory</button>
     </article>)}
    </div>)}
    <details><summary>Earlier soft preferences</summary>{view.entries.filter(e=>e.status==='superseded').map(e=><p key={e.id}>{e.text} <small>Historical; excluded from model requests.</small></p>)}</details>
    <details open={manualOpen} onToggle={e=>setManualOpen(e.currentTarget.open)}><summary>Manual context tools</summary>
    <form hidden={!manualOpen} onSubmit={e=>{e.preventDefault();void mutate({action:editing?'edit':'save',epoch:view.epoch,...scoped(scope==='deck'),id:editing?.id,version:editing?.version,text,topic,kind,strength,origin:suggestion?'user_confirmed_suggestion':'user_direct',confirmed:suggestion?confirmed:undefined,valid_until:expires?new Date(expires).toISOString():undefined})}}>
     <h3>{editing?'Edit context':'Add curated context'}</h3>
     <label>Memory scope<select aria-label="Memory scope" value={scope} disabled={!ready||!!editing} onChange={e=>{setScope(e.target.value);setKind(e.target.value==='deck'?'plan':'preference');setStrength('soft')}}><option value="global">General</option><option value="deck" disabled={!view.deck}>This deck</option></select></label>
     <label>Topic<input aria-label="Memory topic" value={topic} disabled={!ready||!!editing} maxLength={64} pattern="[a-z][a-z0-9_.-]*" onChange={e=>setTopic(e.target.value)}/></label>
     <label>Kind<select aria-label="Memory kind" value={kind} disabled={!ready} onChange={e=>setKind(e.target.value)}><option value="preference">Preference</option>{scope==='deck'&&<><option value="plan">Plan</option><option value="constraint">Constraint</option></>}<option value="hypothesis">Hypothesis (unverified)</option></select></label>
     {scope==='deck'&&<label><input type="checkbox" checked={strength==='constraint'} disabled={!ready} onChange={e=>setStrength(e.target.checked?'constraint':'soft')}/>Treat as a deck constraint (not a verified gameplay rule)</label>}
     <label>Expires (optional)<input aria-label="Memory expiration" type="datetime-local" value={expires} disabled={!ready} onChange={e=>setExpires(e.target.value)}/></label>
     <label>Context<textarea aria-label="Memory text" value={text} maxLength={512} disabled={!ready} onChange={e=>setText(e.target.value)}/></label>
     <label><input type="checkbox" checked={suggestion||kind==='hypothesis'} disabled={!ready||kind==='hypothesis'} onChange={e=>{setSuggestion(e.target.checked);setConfirmed(false)}}/>This is a suggestion, not an established fact</label>
     {(suggestion||kind==='hypothesis')&&<label><input type="checkbox" checked={confirmed} onChange={e=>{setConfirmed(e.target.checked);setSuggestion(true)}}/>I confirm saving this suggestion as unverified context</label>}
     <button disabled={!ready||!text.trim()||((suggestion||kind==='hypothesis')&&!confirmed)}>Save context</button>{editing&&<button type="button" onClick={()=>{setEditing(null);setText('')}}>Cancel edit</button>}
    </form></details>
   </>}
   <p>Clear, unambiguous preferences can be remembered automatically with Undo. Questions, quotes and temporary preferences are not silently stored. Tentative preferences need your confirmation. You can also correct or forget a specific memory in chat. Forget suppresses future model use and keeps a local tombstone until deliberately undone. Visible messages and old backups are separate.</p>
  </details>{error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
 </section>
}
