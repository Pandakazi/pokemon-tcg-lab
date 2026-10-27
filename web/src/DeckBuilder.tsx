import {PrintingLabel,type PrintingMetadata} from './PrintingLabel'
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { finishLabel, loadDetail, type Card, type Ownership } from './api'
import { CardImage } from './CardTile'
import { useCardPreview } from './AssociatedCardPreview'
import { useCompetitiveHover, CompetitivePopup } from './Competitive'

type Allocation = PrintingMetadata & {printing_id:string;variant:string;quantity:number;available:boolean;owned:Ownership|null}
type Entry = {identity:string;quantity:number;allocations:Allocation[];printing_id:string;variant:string;name:string;category:string;presentation_available:boolean;owned:Ownership|null}
export type Workspace = {schema_version:2;runtime_revision?:string;defaults:Record<string,{printing_id:string;variant:string;available:boolean}>;revision:number;deck:{id:string;name:string;format:string;entries:Entry[];has_saved:boolean;dirty:boolean};validation:{state:'EMPTY'|'IN PROGRESS'|'VALID'|'INVALID';total:number;categories:Record<string,number>;reasons:string[];unknown:string[];limitations:string[]};saved:{id:string;name:string;updated_at:string}[]}
type Command = {action:'quantity'|'remove'|'default_printing'|'rename'|'save'|'new'|'open';printing_id?:string;variant?:string;identity?:string;delta?:number;name?:string;deck_id?:string;discard?:boolean;exact?:boolean}
export type CopySource = {source:'tournament'|'composite';key:string;window:string}
type Context = {trayView:'list'|'gallery';setTrayView:(view:'list'|'gallery')=>void;data:Workspace|null;error:string;pending:number;send:(command:Command)=>void;copyResearch:(source:CopySource,discard:boolean)=>Promise<void>;reload:()=>void;active:boolean}
const DeckContext=createContext<Context|null>(null)
export const useDeck=()=>useContext(DeckContext)
export const useBuilder=()=>{const context=useDeck();return context?.active?context:null}
export const detailPath=(id:string,builder:boolean)=>`${builder?'/deck-builder':''}/cards/${encodeURIComponent(id)}`

async function request(command?:Command,revision?:number):Promise<Workspace> {
 const response=await fetch('/api/v1/deck-workspace',command?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...command,schema_version:2,revision})}:undefined)
 const data=await response.json()
 if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Unable to store deck changes. Reload the stored draft before continuing.')
 if(data.schema_version!==2||!Number.isInteger(data.revision)||!data.defaults||!data.deck?.entries?.every((e:Entry)=>Array.isArray(e.allocations)))throw new Error('Deck API is out of date. Restart the API and reload.')
 return data
}
export function DeckProvider({children}:{children:ReactNode}) {
 const location=useLocation(),active=location.pathname.startsWith('/deck-builder')
 const [data,setData]=useState<Workspace|null>(null),[error,setError]=useState(''),[pending,setPending]=useState(0)
 const current=useRef<Workspace|null>(null),queue=useRef(Promise.resolve()),blocked=useRef(false),loading=useRef(false)
 const copying=useRef(false)
 const [trayView,setTrayView]=useState<'list'|'gallery'>('list')
 const apply=(value:Workspace)=>{current.current=value;setData(value)}
 const reload=()=>{
  if(loading.current)return
  loading.current=true;setPending(n=>n+1)
  queue.current=queue.current.then(async()=>{try{apply(await request());blocked.current=false;setError('')}catch(e){setError(e instanceof Error?e.message:'Unable to load deck.');blocked.current=true}finally{loading.current=false;setPending(n=>n-1)}})
 }
 useEffect(()=>{if(active&&!current.current&&!loading.current&&!blocked.current)reload()},[active])
 useEffect(()=>{
  const warn=(e:BeforeUnloadEvent)=>{if(pending){e.preventDefault();e.returnValue=''}}
  window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn)
 },[pending])
 const send=(command:Command)=>{
  if(copying.current||blocked.current||!current.current)return
  setPending(n=>n+1)
  queue.current=queue.current.then(async()=>{
   try{if(!blocked.current)apply(await request(command,current.current!.revision))}
   catch(e){blocked.current=true;setError(`${e instanceof Error?e.message:'Deck update failed.'} Further queued edits were stopped. Reload the stored draft to reconcile before continuing.`)}
   finally{setPending(n=>n-1)}
  })
 }
 const copyResearch=async(source:CopySource,discard:boolean)=>{
  if(copying.current||pending||blocked.current||!current.current)throw new Error('Wait for deck changes to finish or reload the active deck before copying.')
  copying.current=true;setPending(n=>n+1)
  try {
   const response=await fetch('/api/v1/deck-workspace/copy-research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...source,discard,schema_version:2,revision:current.current.revision})})
   const result=await response.json()
   if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'Copy failed. Reload the active deck before retrying.')
   apply(result)
  } finally {copying.current=false;setPending(n=>n-1)}
 }
 return <DeckContext.Provider value={{trayView,setTrayView,data,error,pending,send,copyResearch,reload,active}}>{children}</DeckContext.Provider>
}

export function ReadOnlyOwnership({card,detail=false}:{card:Card;detail?:boolean}) {
 const owned=card.ownership
 if(!owned)return <p>Ownership unavailable</p>
 return <div className="deck-ownership"><strong>OWNED</strong> <span>{detail?owned.quantity:owned.library_total}</span>
  {detail&&<><p>{finishLabel(owned.variant)} — this variation: {owned.quantity}</p><p>Function total: {owned.functional_total}</p></>}
 </div>
}
export function DeckControls({card,exact=false,detail=false}:{card:Card;exact?:boolean;detail?:boolean}) {
 const builder=useBuilder()
 if(!builder)return null
 const {data,error,send}=builder,key=card.deck_identity
 const entry=data?.deck.entries.find(e=>e.identity===key),total=entry?.quantity||0
 const quantity=exact?(entry?.allocations.find(a=>a.printing_id===card.id&&a.variant===card.ownership?.variant)?.quantity||0):total
 const change=(delta:number)=>send({action:'quantity',printing_id:card.id,variant:card.ownership?.variant,delta,exact})
 return <div className="deck-card-controls">
  {!exact&&<span>{detail?'Add to deck':'In deck'}</span>}
  <div className="deck-stepper"><button disabled={!data||!!error||!quantity||!key} aria-label={`Remove ${card.name} from deck`} onClick={()=>change(-1)}>−</button>
   <output aria-label={`${card.name} deck quantity`}>{quantity}</output>
   <button disabled={!data||!!error||!key} aria-label={`Add ${card.name} to deck`} onClick={()=>change(1)}>+</button></div>
  {!key&&<small>Restart the API to enable deck controls.</small>}
  {exact&&<small>Total in deck: {total}</small>}
 </div>
}

function TrayArtwork({entry}:{entry:Entry}) {
 const [card,setCard]=useState<Card|null>(null),location=useLocation(),hover=useCompetitiveHover(entry.presentation_available)
 useEffect(()=>{const abort=new AbortController();setCard(null)
  loadDetail(entry.printing_id,abort.signal,entry.variant).then(r=>{if(!abort.signal.aborted)setCard(r.card)}).catch(()=>{})
  return()=>abort.abort()
 },[entry.printing_id,entry.variant])
 return <><Link className="tray-art-link" to={`${detailPath(entry.printing_id,true)}?variant=${encodeURIComponent(entry.variant)}`} state={{library:location.pathname+location.search,libraryState:location.state}} aria-label={`Inspect ${entry.name} from tray`}>
  {card?<CardImage card={card} previewEnabled={false} finish={entry.variant} artworkEvents={{onPointerEnter:e=>hover.enter(e.currentTarget),onPointerLeave:hover.leave}}/>:<div className="tray-art-fallback">{entry.name}<small>Artwork unavailable</small></div>}
 </Link><strong className="tray-count" aria-label={`${entry.name} tray quantity`}>×{entry.quantity}</strong>
 <CompetitivePopup id={entry.printing_id} name={entry.name} deckIdentity={entry.identity} hover={hover}/></>
}

// Keep navigation intact while previewing the exact printing/finish of this link.
function TrayPreviewLink({printing,variant,name,available,to,state,children,title}:{printing:string;variant:string;name:string;available:boolean;to:string;state:unknown;children:ReactNode;title?:string}) {
 const [requested,setRequested]=useState(false),[card,setCard]=useState<Card|null>(null)
 const hover=useCardPreview(name,undefined,undefined,<>{card?<CardImage card={card} eager previewEnabled={false} finish={variant}/>:<p>{available?'Artwork unavailable':'Presentation unavailable'}</p>}<small><PrintingLabel printing={printing} set_name={card?.set.name} collector_number={card?.localId} variant={variant}/></small></>,{hideName:true})
 useEffect(()=>{
  if(!requested||!available)return
  const abort=new AbortController()
  loadDetail(printing,abort.signal,variant).then(result=>{if(!abort.signal.aborted)setCard(result.card)}).catch(()=>{})
  return()=>abort.abort()
 },[requested,available,printing,variant])
 return <><Link to={to} state={state} title={title} aria-describedby={hover.open?hover.tooltipId:undefined}
  onPointerEnter={e=>{setRequested(true);hover.enter(e.currentTarget)}} onPointerLeave={hover.leave}
  onFocus={e=>{setRequested(true);hover.show(e.currentTarget)}} onBlur={hover.leave}>{children}</Link>{hover.preview}</>
}

export function DeckTray() {
 const builder=useBuilder(),location=useLocation()
 const [opening,setOpening]=useState(false),[renaming,setRenaming]=useState(false),[name,setName]=useState('')
 if(!builder)return null
 const {data,error,pending,send,reload,trayView,setTrayView}=builder
 const switchDeck=(action:'new'|'open',deck_id?:string)=>{
  if(data?.deck.dirty&&!window.confirm('Discard changes to the active draft? Cancel to save it first.'))return
  send({action,deck_id,discard:!!data?.deck.dirty});setOpening(false)
 }
 return <aside className="deck-tray" aria-label="Active deck">
  <header><h2>Active deck</h2>{data&&<><h3>{data.deck.name}</h3><span>Standard</span></>}
   <div className="deck-actions"><button disabled={!data||!!pending||!!error||renaming} onClick={()=>switchDeck('new')}>New</button>
    <button disabled={!data||!!pending||!!error||renaming} onClick={()=>setOpening(v=>!v)}>Open</button>
    <button disabled={!data||!!pending||!!error||renaming} onClick={()=>send({action:'save'})}>Save</button>
    <button disabled={!data||!!pending||!!error||renaming} onClick={()=>{setOpening(false);setName(data!.deck.name);setRenaming(true)}}>Rename</button></div>
   {renaming&&<form onSubmit={e=>{e.preventDefault();if(name.trim()){send({action:'rename',name});setRenaming(false)}}}><input aria-label="Deck name" autoFocus maxLength={100} value={name} onChange={e=>setName(e.target.value)}/><button disabled={!name.trim()||!!pending||!!error}>Apply name</button><button type="button" onClick={()=>setRenaming(false)}>Cancel</button></form>}
   {opening&&<div className="deck-open" aria-label="Saved decks">{data?.saved.length?data.saved.map(d=><button key={d.id} onClick={()=>switchDeck('open',d.id)}>{d.name}</button>):<p>No saved decks yet.</p>}</div>}
  </header>
  {error&&<div role="alert"><p>{error}</p><button disabled={!!pending} onClick={reload}>Reload stored draft</button></div>}
  {!data&&!error&&<p role="status">Loading deck…</p>}
  {data&&<><section className="deck-validation" aria-label="Deck validation">
   <strong>{data.validation.total} / 60</strong> <span className={`deck-state state-${data.validation.state.replace(/ /g,'-').toLowerCase()}`}>{data.validation.state}</span>
   <p>Pokémon {data.validation.categories.Pokemon||0} · Trainers {data.validation.categories.Trainer||0} · Energy {data.validation.categories.Energy||0}</p>
   {data.validation.state==='IN PROGRESS'&&<p>{60-data.validation.total} cards remaining</p>}
   {!!data.validation.reasons.length&&<ul>{data.validation.reasons.map(r=><li key={r}>{r}</li>)}</ul>}
   {!!data.validation.unknown.length&&<details open><summary>Legality needs verification</summary><ul>{data.validation.unknown.map(r=><li key={r}>{r}</li>)}</ul></details>}
   {!!data.validation.limitations.length&&<details><summary>Supported checks</summary>{data.validation.limitations.map(r=><p key={r}>{r}</p>)}</details>}
  </section>
  <div className="research-modes tray-modes" role="group" aria-label="Deck tray view">{(['list','gallery'] as const).map(view=><button key={view} aria-label={`${view==='list'?'List':'Gallery'} tray view`} aria-pressed={trayView===view} onClick={()=>setTrayView(view)}>{view==='list'?'List':'Gallery'}</button>)}</div>
  <div className={`deck-entries ${trayView==='gallery'?'tray-gallery':''}`}>{!data.deck.entries.length&&<p>Choose cards from the Library to begin.</p>}
   {['Pokemon','Trainer','Energy'].map(category=>{const entries=data.deck.entries.filter(e=>e.category===category);return entries.length?<section key={category}><h3>{category==='Pokemon'?'Pokémon':category}</h3>{entries.map(entry=><article key={entry.identity}>
    {trayView==='gallery'&&<TrayArtwork entry={entry}/>}
    {trayView==='list'?<TrayPreviewLink key={`${entry.printing_id}:${entry.variant}`} printing={entry.printing_id} variant={entry.variant} name={entry.name} available={entry.presentation_available} to={`${detailPath(entry.printing_id,true)}?variant=${encodeURIComponent(entry.variant)}`} state={{library:location.pathname==='/deck-builder'?location.pathname+location.search:location.state?.library||'/deck-builder'}} title={entry.name}>{entry.name}</TrayPreviewLink>:<Link to={`${detailPath(entry.printing_id,true)}?variant=${encodeURIComponent(entry.variant)}`} state={{library:location.pathname==='/deck-builder'?location.pathname+location.search:location.state?.library||'/deck-builder'}} title={entry.name}>{entry.name}</Link>}
    {trayView==='list'&&entry.allocations.map(a=><small key={`${a.printing_id}:${a.variant}`}><TrayPreviewLink printing={a.printing_id} variant={a.variant} name={entry.name} available={a.available} to={`${detailPath(a.printing_id,true)}?variant=${encodeURIComponent(a.variant)}`} state={{library:location.state?.library||'/deck-builder'}}><PrintingLabel printing={a.printing_id} set_name={a.set_name} collector_number={a.collector_number} variant={a.variant}/></TrayPreviewLink> ×{a.quantity}{!a.available?' · Presentation unavailable':''}</small>)}
    <div className="deck-stepper"><button disabled={!!error||!entry.presentation_available} aria-label={`Decrease ${entry.name} in tray`} onClick={()=>send({action:'quantity',printing_id:entry.printing_id,variant:entry.variant,delta:-1})}>−</button><output>{entry.quantity}</output><button disabled={!!error||!entry.presentation_available} aria-label={`Increase ${entry.name} in tray`} onClick={()=>send({action:'quantity',printing_id:entry.printing_id,variant:entry.variant,delta:1})}>+</button><button disabled={!!error} aria-label={`Remove all ${entry.name}`} onClick={()=>send({action:'remove',identity:entry.identity})}>Remove</button></div>
    {trayView==='list'&&<small>Owned (function): {entry.owned?.functional_total??'unknown'} · Ownership does not limit deck building</small>}
   </article>)}</section>:null})}
  </div><footer role="status">{pending?'Storing changes…':data.deck.dirty?'Draft stored · changes not saved to named deck':data.deck.has_saved?'Saved':'New draft'}<button disabled={!!pending} onClick={reload} aria-label="Refresh active deck">↻</button></footer></>}
 </aside>
}
