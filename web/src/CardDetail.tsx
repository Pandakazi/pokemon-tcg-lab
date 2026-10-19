import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router'
import { loadDetail, classification, withOwnership, type Detail, type Ownership } from './api'
import { MagnifiedArt } from './MagnifiedArt'
import { QuantityControls } from './QuantityControls'
import { Variations } from './Variations'
import { CompetitiveDashboard, competitiveSections } from './Competitive'
import { useBuilder, ReadOnlyOwnership, DeckControls } from './DeckBuilder'
import { useResearchAgent } from './ResearchAgent'

export function CardDetail() {
 const {printingId=''}=useParams()
 const location=useLocation()
 const builder=useBuilder()
 const agent=useResearchAgent()
 const [params]=useSearchParams(),variant=params.get('variant')||undefined
 const [tab,setTab]=useState<'info'|'variations'>('info'),[revision,setRevision]=useState(0)
 const [data,setData]=useState<Detail|null>(null), [error,setError]=useState(''), [attempt,setAttempt]=useState(0)
 const title=useRef<HTMLHeadingElement>(null)
 useEffect(()=>{
  const controller=new AbortController();setData(null);setError('');setTab('info')
  loadDetail(printingId,controller.signal,variant).then(result=>{if(!controller.signal.aborted)setData(result)})
   .catch(reason=>{if(!controller.signal.aborted)setError(reason instanceof Error?reason.message:'Unable to load this printing.')})
  return ()=>controller.abort()
 },[printingId,variant,attempt])
 useEffect(()=>{if(data)title.current?.focus()},[data?.card.id,data?.card.ownership?.variant])
 const card=data?.card.id===printingId?data.card:undefined
 useEffect(()=>{if(builder)agent.select(null)},[printingId,variant,location.key])
 useEffect(()=>{
  if(card&&builder?.data?.deck.entries.some(e=>e.identity===card.deck_identity))
   agent.select({printing:card.id,name:card.name,identity:card.deck_identity,variant:card.ownership?.variant})
 },[card?.id,card?.ownership?.variant,!!builder?.data,location.key])
 function changed(id:string,owned:Ownership) {setData(old=>old?{...old,card:withOwnership(old.card,id,owned)}:old)}
 return <main className="detail-page">
  <Link to={location.state?.library || (builder?'/deck-builder':'/')} state={location.state?.libraryState}>← Back to {/\/(archetypes|tournament-decks)\//.test(location.state?.library||'')?'research':builder?'Deck Builder':'library'}</Link>
  {!card && !error && <p role="status">Loading card…</p>}
  {error && <div role="alert"><h1>Card could not be loaded</h1><p>{error}</p><button onClick={()=>setAttempt(v=>v+1)}>Retry</button></div>}
  {card && data && <>
   <div className="detail-layout"><div className="detail-art"><MagnifiedArt key={card.id} card={card}/>
    {builder?<><ReadOnlyOwnership card={card} detail/><DeckControls card={card} detail/></>:card.ownership && <><p className="collection-label">Add to collection</p><QuantityControls id={card.id} ownership={card.ownership} onChange={(id,o)=>{changed(id,o);setRevision(v=>v+1)}}/>
     <p>Functional total: <output aria-label="Functional total" aria-live="polite">{card.ownership.functional_total}</output></p></>}
    <div className="detail-research-actions" aria-label="Card research actions">
     <button onClick={()=>{agent.select({printing:card.id,name:card.name,identity:card.deck_identity,variant:card.ownership?.variant,pool:false});document.getElementById('research-question')?.focus()}}>Ask About This Card</button>
     <button onClick={()=>{agent.select({printing:card.id,name:card.name,identity:card.deck_identity,variant:card.ownership?.variant,pool:true});document.getElementById('research-question')?.focus()}}>Find Similar Cards</button>
     <nav aria-label="Competitive research sections">{competitiveSections.map(section=><a key={section.id} href={`#${section.id}`} onClick={e=>{
      const target=document.getElementById(section.id)
      if(target){e.preventDefault();target.scrollIntoView({block:'start'});target.focus({preventScroll:true})}
     }}>{section.label}</a>)}</nav>
    </div>
   </div>
    <section className="detail-info-panel" aria-label="Card information">
     <div className="detail-info-tabs" role="tablist" aria-label="Card information view" onKeyDown={e=>{
      if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return
      e.preventDefault()
      const next=e.key==='Home'?'info':e.key==='End'?'variations':tab==='info'?'variations':'info'
      setTab(next);document.getElementById(`detail-tab-${next}`)?.focus()
     }}>
      <button id="detail-tab-info" role="tab" aria-selected={tab==='info'} aria-controls="detail-card-info" tabIndex={tab==='info'?0:-1} onClick={()=>setTab('info')}>Card Info</button>
      <button id="detail-tab-variations" role="tab" aria-selected={tab==='variations'} aria-controls="detail-variations" tabIndex={tab==='variations'?0:-1} onClick={()=>setTab('variations')}>Variations</button>
     </div>
     <p className="source-note">CARD DETAILS · EXACT PRINTING</p><h1 ref={title} tabIndex={-1}>{card.name}</h1>
     <div id="detail-card-info" role="tabpanel" aria-labelledby="detail-tab-info" hidden={tab!=='info'}>
     <p>{classification(card)}</p><dl>
      <dt>Printing ID</dt><dd><code>{card.id}</code></dd>
      <dt>Set</dt><dd>{card.set.name || card.set.id} ({card.set.id}{card.set.code?` / ${card.set.code}`:''})</dd>
      <dt>Collector number</dt><dd>{card.localId}</dd>
      {card.rarity && <><dt>Rarity</dt><dd>{card.rarity}</dd></>}
      {card.regulationMark && <><dt>Regulation mark</dt><dd>{card.regulationMark}</dd></>}
      {card.evolveFrom && <><dt>Evolves from</dt><dd>{card.evolveFrom}</dd></>}
      {card.suffix && <><dt>Rule-box label</dt><dd>{card.suffix}</dd></>}
      {card.illustrator && <><dt>Illustrator</dt><dd><Link to={`/?${new URLSearchParams({illustrators:card.illustrator})}`}>{card.illustrator}</Link></dd></>}
     </dl>
     <h2>Card text</h2>
     {card.abilities?.map((a,i)=><section className="rule-text" key={`ability-${i}`}><h3>{a.type || 'Ability'}{a.name?` — ${a.name}`:''}</h3><p>{a.effect}</p></section>)}
     {card.attacks?.map((a,i)=><section className="rule-text" key={`attack-${i}`}><h3>{a.name || 'Attack'}{a.damage!==undefined?` · ${a.damage}`:''}</h3>{a.cost?.length?<p>Cost: {a.cost.join(' / ')}</p>:null}<p>{a.effect}</p></section>)}
     {card.effect && <p className="rule-text">{card.effect}</p>}
     {card.rules?.map((rule,i)=><p className="rule-text" key={i}>{rule}</p>)}
     {!card.effect && !card.rules?.length && !card.attacks?.length && !card.abilities?.length && <p>No rules text supplied for this printing.</p>}
     {card.description && <p>{card.description}</p>}
     <dl>{card.weaknesses?.length?<><dt>Weakness</dt><dd>{card.weaknesses.map(v=>`${v.type} ${v.value ?? ''}`).join(', ')}</dd></>:null}
      {card.resistances?.length?<><dt>Resistance</dt><dd>{card.resistances.map(v=>`${v.type} ${v.value ?? ''}`).join(', ')}</dd></>:null}
      {card.retreat!==undefined && <><dt>Retreat cost</dt><dd>{card.retreat}</dd></>}
     </dl>
     <h2>Source legality</h2><p>{Object.entries(card.legal || {}).map(([format,legal])=>`${format}: ${legal?'legal':'not legal'}`).join(' · ') || 'Not supplied'}</p>
     <p className="source-note">Source: {data.source}<br/>Checked: {data.checked_at}<br/>Fetched: {data.fetched_at}<br/>Legality reflects dated source flags; a missing format is unknown.</p>
     </div>
     <div id="detail-variations" className="detail-variation-thumbnails" role="tabpanel" aria-labelledby="detail-tab-variations" hidden={tab!=='variations'}>
      {tab==='variations' && <Variations key={printingId} id={printingId} revision={revision} onChange={changed}/>}
     </div>
    </section></div>
   <CompetitiveDashboard key={printingId} id={printingId}/>
  </>}
 </main>
}
