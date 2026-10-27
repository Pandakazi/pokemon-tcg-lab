import {useEffect,useRef,useState} from 'react'
import {ProfessorContext,MemoryUsed,type MemoryReceipt,type UsedMemory} from './ProfessorContext'
import {publishAgentStatus,useAgentSettingsRevision} from './AgentStatus'
import {useDeck} from './DeckBuilder'
import {useCompetitiveTimeframe} from './Competitive'
import {EvidenceValue,ValidationDetails,messages,useResearchAgent} from './ResearchAgent'
import {ResearchCardText,type ResearchCard} from './ResearchCardText'
import {AgentMarkdown} from './AgentMarkdown'
import {useNamedCardReferences} from './useNamedCardReferences'
import {orderedDeck,deckListText} from './DeckListText'

type Evidence={id:string;kind:'fact'|'evidence';title:string;printing?:string;value:Record<string,unknown>;[key:string]:unknown}
type Envelope={content_hash:string;selected:{printing:string;variant?:string}|null;revision:number|null;window:string;as_of:string;proof_requested:boolean;evidence:Evidence[];omissions:string[]}
type ProposedCard={card_id:string;printing_id:string;canonical_name:string;quantity:number;category?:string;current_quantity?:number;validated?:boolean}
type Proposal={status:string;lifecycle:string;kind:string;name:string;source_revision:number|null;validation_status:string;legality_status:string;total_cards:number;category_subtotals?:Record<string,number>;cards:ProposedCard[];adds:ProposedCard[];removes:ProposedCard[];unresolved:{name:string;quantity:number;role:string}[];hard_validation:string[];strategic_diagnostics:string[];repair_notes:string[];alternatives:unknown[];premises:unknown[];limitations?:string[]}
type Result={status:string;conversation_id?:string;memory?:UsedMemory;memory_receipt?:MemoryReceipt;memory_context_cleared?:boolean;answer:null|{paragraphs:{text:string;evidence:string[]}[];facts:Evidence[];proposal?:Proposal;notices?:string[];historical_snapshot?:boolean;artifact_id?:string;completion?:{status:string;repair_attempts:number}};envelope?:Envelope;contract_diagnostics?:unknown;execution?:{provider:string;model:string;latency_ms:number}}
type Turn={question:string;result:Result;contextKey:string}

function AnswerView({result}:{result:Result}) {
 const [inspected,inspect]=useState<string|null>(null),[requestedEvidence,setRequestedEvidence]=useState(false)
 const showEvidence=requestedEvidence||!!inspected||!!result.envelope?.proof_requested
 const evidence=result.envelope?.evidence||[]
 const cards:ResearchCard[]=evidence.filter(e=>e.printing).map(e=>({id:e.id,name:e.title,printing:e.printing!}))
 const catalogCards=useNamedCardReferences(result.answer?JSON.stringify(result.answer):'',cards.map(c=>c.printing))
 const components:ResearchCard[]=[]
 for(const e of evidence)for(const key of ['attacks','abilities']){
  const values=e.value[key]
  if(Array.isArray(values))for(const c of values)if(c&&typeof c.name==='string'&&typeof c.effect==='string')components.push({id:e.id,name:c.name,printing:e.printing||'',printedText:c.effect})
 }
 // Ambiguous component names never silently resolve to a different printed effect.
 const aliases=[...catalogCards,...components.filter(c=>components.filter(other=>other.name===c.name&&other.printedText!==c.printedText).length===0)]
 return <>
 {!result.answer&&<><p role="alert">{messages[result.status]||'No completed answer is available. No automatic retry was made.'}</p><ValidationDetails value={result.contract_diagnostics}/></>}
 {result.answer&&<article aria-label="Agent answer">
  {result.answer.completion?.status==='incomplete'&&<p role="status">I could not finish a legal 60-card list within the bounded repair pass. This is still an incomplete proposal.</p>}
  {result.answer.historical_snapshot&&<p className="source-note">Previously proposed artifact — original validation snapshot, separate from the active deck.</p>}
  {result.answer.notices?.map(code=><p className="source-note" key={code}>{({missing_artifact:'No structured list or changes were supplied. This remains a discussion, not a completed deck.',empirical_claim_unverified:'I do not have tournament evidence establishing that claim.',printed_fact_review:'That card detail needs a closer look; I have kept the relevant card information available below.',printing_judgment_withheld:'A claim based only on set or printing differences was withheld. Compare the actual mechanics.',unsupported_healing_withheld:'An unsupported damage-healing claim was withheld. Check the supplied exact card text.'} as Record<string,string>)[code]}</p>)}
  {result.answer.proposal&&<ProposalView proposal={result.answer.proposal} cards={aliases} inspect={inspect}/>}
  {result.answer.paragraphs.map((p,i)=><div key={i}><AgentMarkdown text={p.text} cards={aliases} inspect={inspect}/>{p.evidence.length>0&&<button className="source-note" aria-label={`Inspect support for paragraph ${i+1}`} onClick={()=>inspect(p.evidence[0])}> · evidence</button>}</div>)}
  {!showEvidence&&evidence.length>0&&<button className="source-note" onClick={()=>setRequestedEvidence(true)}>Show sources</button>}
 </article>}
 {result.envelope&&showEvidence&&<section className="research-evidence" aria-label="Sources and card facts">
  <h3>Sources and card facts</h3><p>Card data and recorded results support factual claims. Recommendations are judgment, not proof of an improvement.</p>
  {evidence.map(e=><details key={e.id} open={inspected===e.id||undefined}><summary>{e.title} · {e.source==='TCGdex'?'Printed card data':'Local recorded evidence'}</summary><EvidenceValue value={Object.fromEntries(Object.entries(e.value).filter(([key])=>!['id','schema_version','content_hash','references','execution_authorized'].includes(key)))}/>{typeof e.url==='string'&&e.url.startsWith('https://')&&<a href={e.url} target="_blank" rel="noreferrer">Source</a>}</details>)}
  {!evidence.length&&<p>No local source establishes this point; the answer is strategic judgment.</p>}
  {(inspected||requestedEvidence)&&<button onClick={()=>{inspect(null);setRequestedEvidence(false)}}>Close sources</button>}
 </section>}

 </>
}

function ProposalView({proposal:p,cards,inspect}:{proposal:Proposal;cards:ResearchCard[];inspect:(id:string)=>void}){
 const [showChecks,setShowChecks]=useState(false),[copyStatus,setCopyStatus]=useState('')
 const [copyPending,setCopyPending]=useState(false),[copyWarning,setCopyWarning]=useState('')
 const copyFlight=useRef(false)
 const copyTimer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined)
 useEffect(()=>()=>clearTimeout(copyTimer.current),[])
 const copy=async()=>{
  if(copyFlight.current)return
  copyFlight.current=true;setCopyPending(true);setCopyWarning('');clearTimeout(copyTimer.current);setCopyStatus('')
  try{
   const exported=await deckListText(p.cards)
   try{await navigator.clipboard.writeText(exported.text)}catch{throw new Error('Couldn’t copy. Clipboard access is unavailable.')}
   setCopyStatus('Copied');setCopyWarning(exported.warnings.join(' '));copyTimer.current=setTimeout(()=>setCopyStatus(''),2000)
  }catch(error){setCopyStatus(error instanceof Error?error.message:'PTCGL export is unavailable. Nothing was copied.')}
  finally{copyFlight.current=false;setCopyPending(false)}
 }
 const alternatives=p.alternatives.flatMap(group=>{
  if(!group||typeof group!=='object'||!('candidates' in group)||!Array.isArray(group.candidates))return []
  return group.candidates.flatMap(candidate=>candidate&&typeof candidate.canonical_name==='string'&&typeof candidate.printing_id==='string'?[{id:`alternative-${candidate.printing_id}`,name:candidate.canonical_name,printing:candidate.printing_id}]:[])
 })
 // Only unambiguous exact-printing alternatives receive a preview.
 const alternativeCards=alternatives.filter(c=>!alternatives.some(other=>other.name===c.name&&other.printing!==c.printing))
 const proposalCards=[...cards.filter(c=>!c.candidates),...[...p.cards,...p.adds,...p.removes].map(c=>({id:`proposal-${c.printing_id}`,name:c.canonical_name,printing:c.printing_id})),...cards.filter(c=>c.candidates)]
 const text=(s:string)=><ResearchCardText text={s} cards={proposalCards} inspect={id=>{if(!id.startsWith('proposal-'))inspect(id)}}/>
 const alternativeText=(s:string)=><ResearchCardText text={s} cards={[...alternativeCards,...cards]} inspect={()=>{}}/>
 return <section aria-label="Proposed deck review" className="research-context">
  <h3>{p.kind==='diff'?'Proposed changes':p.kind==='list'?'Proposed deck':'Card premise review'}{p.name?` · ${p.name}`:''}</h3>
  <p>Proposal only — nothing has been applied or saved.</p>
  {p.source_revision!==null&&<p>Source revision: {p.source_revision}</p>}
  {p.kind!=='premises'&&<><p>{p.total_cards} resolved cards · {p.validation_status==='VALIDATED'?'Passes supported construction checks':p.validation_status==='STALE'?'Source changed — needs review':p.lifecycle==='DRAFT'?'Partial shell — not a finished list':'Needs repair before use'}</p>
   {p.kind==='diff'&&(['removes','adds'] as const).map(key=><div key={key}><h3>{key==='removes'?'Proposed cuts':'Proposed additions'}</h3><ul>{orderedDeck(p[key]).map((c,i)=><li key={i}>{c.quantity} × {text(c.canonical_name)} · currently {c.current_quantity}{c.validated===false?' · cut not valid':''}</li>)}</ul></div>)}
   {p.category_subtotals&&<p aria-label="Calculated category subtotals">{['Pokemon','Trainer','Energy'].filter(category=>category in p.category_subtotals!).map(category=>`${category==='Pokemon'?'Pokémon':category}: ${p.category_subtotals![category]}`).join(' · ')} · Total: {p.total_cards}</p>}
   <details open={p.kind==='list'}><summary>{p.kind==='list'?'Resolved list':'Resulting proposed list'}</summary><ul>{orderedDeck(p.cards).map((c,i)=><li key={i}>{c.quantity} × {text(c.canonical_name)} <small>{c.printing_id}</small></li>)}</ul></details>
   {!!p.cards.length&&<><button disabled={copyPending} onClick={()=>void copy()}>{copyPending?'Preparing copy…':'Copy Deck List'}</button><span role="status">{copyStatus}</span>{copyWarning&&<p className="source-note">{copyWarning}</p>}{!!p.unresolved.length&&<small> Copies resolved cards only; this list is incomplete.</small>}</>}
   {showChecks&&!!p.unresolved.length&&<ul>{p.unresolved.map((c,i)=><li key={i}>{c.quantity} slots — {c.role||c.name} [unresolved]</li>)}</ul>}
  </>}
  {(p.hard_validation.length>0||p.unresolved.length>0||p.strategic_diagnostics.length>0||p.alternatives.length>0||p.premises.length>0||p.repair_notes.length>0)&&<button className="source-note" onClick={()=>setShowChecks(v=>!v)}>{showChecks?'Hide details':'Review deck details'}</button>}
  {showChecks&&<div aria-label="Deck review details">
  {p.repair_notes.map((s,i)=><p key={i}>{text(s)}</p>)}
  {!!p.hard_validation.length&&<div><h3>Construction issues</h3><ul>{p.hard_validation.map((s,i)=><li key={i}>{text(s)}</li>)}</ul></div>}
  {!!p.strategic_diagnostics.length&&<div><h3>Strategic checks — advisory</h3><ul>{p.strategic_diagnostics.map((s,i)=><li key={i}>{text(s)}</li>)}</ul></div>}
  {!!p.alternatives.length&&<details><summary>Role-preserving alternatives</summary><EvidenceValue value={p.alternatives} renderString={alternativeText}/></details>}
  {!!p.premises.length&&<details><summary>Resolved card premises</summary><EvidenceValue value={p.premises} renderString={text}/></details>}
  <details><summary>Validation scope</summary><p>Legality: {p.legality_status.replace(/_/g,' ').toLowerCase()}. Strategic quality is a separate judgment.</p><EvidenceValue value={p.limitations} renderString={text}/></details>
  </div>}

 </section>
}

export function ConversationPanel({open,toggle}:{open:boolean;toggle:()=>void}) {
 const {selected,select}=useResearchAgent(),deck=useDeck(),{window}=useCompetitiveTimeframe()
 const [status,setStatus]=useState<{available:boolean;provider:string;model:string;reason?:string}|null>(null)
 const [statusError,setStatusError]=useState(false),[question,setQuestion]=useState(''),[turns,setTurns]=useState<Turn[]>([])
 const [primaryContext,setPrimaryContext]=useState<'selected_card'|'active_deck'|'general'>('general')
 useEffect(()=>{if(selected&&!selected.pool)setPrimaryContext('selected_card')},[selected])
 const hasActiveDeck=!!deck?.data?.deck.entries.length
 const primary=primaryContext==='selected_card'&&!selected?(hasActiveDeck?'active_deck':'general'):primaryContext==='active_deck'&&!hasActiveDeck?(selected?'selected_card':'general'):primaryContext
 const [pending,setPending]=useState(false),[error,setError]=useState('')
 const [useMemory,setUseMemory]=useState(true),[memoryReceipt,setMemoryReceipt]=useState<MemoryReceipt|undefined>(undefined)
 const session=useRef<string|undefined>(undefined),flight=useRef(false),alive=useRef(true)
 const usesDeck=primary!=='general'&&hasActiveDeck
 const contextKey=JSON.stringify([primary,primary==='general'?null:selected?.printing,primary==='general'?null:selected?.variant,usesDeck?deck?.data?.revision:null,window])
 const settingsRevision=useAgentSettingsRevision()
 useEffect(()=>{alive.current=true;const controller=new AbortController()
  fetch('/api/v1/agent/status',{signal:controller.signal}).then(async r=>{if(!r.ok)throw new Error();return r.json()}).then(s=>{if(alive.current&&!controller.signal.aborted){setStatus(s);setStatusError(false);publishAgentStatus(s)}}).catch(()=>{if(alive.current&&!controller.signal.aborted)setStatusError(true)})
  return()=>{alive.current=false;controller.abort()}
 },[settingsRevision])
 const ready=status?.available&&!pending&&(primary==='general'||!deck?.active||!!deck.data||!!deck.error)&&(!usesDeck||!deck?.pending&&!deck?.error)
 const ask=async(prompt=question)=>{
  if(flight.current||!ready||!prompt.trim())return
  flight.current=true;setPending(true);setError('')
  const submitted=prompt.trim(),snapshot=contextKey
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),205000)
  try{
   const response=await fetch('/api/v1/agent/research',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
    body:JSON.stringify({scope:'conversation',use_memory:useMemory,primary_context:primary??undefined,question:submitted,conversation_id:session.current,printing:primary==='general'?undefined:selected?.printing,variant:primary==='general'?undefined:selected?.variant,include_deck:usesDeck,revision:usesDeck?deck?.data?.revision:undefined,window})})
   if(!response.ok)throw new Error()
   const result:Result=await response.json()
   if(alive.current){if(result.memory_receipt)setMemoryReceipt(result.memory_receipt);if(result.conversation_id)session.current=result.conversation_id;setTurns(old=>[...old.slice(-11),{question:submitted,result,contextKey:snapshot}]);setQuestion('')}
  }catch{if(alive.current)setError(controller.signal.aborted?messages.request_timeout:'The request could not complete. No automatic retry was made.')}
  finally{clearTimeout(timer);flight.current=false;if(alive.current)setPending(false)}
 }
 return <aside className={`agent-panel research-agent conversation-agent ${open?'':'collapsed'}`} aria-label="PokéLab Agent">
  <button aria-label="Toggle Agent panel" aria-expanded={open} onClick={toggle}>{open?'PokéLab Agent ›':'‹'}</button>
  <div hidden={!open}>
   <fieldset className="agent-context-switch"><legend>What would you like to talk about?</legend>
    <label aria-disabled={pending}><input type="radio" name="primary-context" checked={primary==='general'} disabled={pending} onChange={()=>setPrimaryContext('general')}/>Ask anything</label>
    <label aria-disabled={!selected||pending}><input type="radio" name="primary-context" checked={primary==='selected_card'} disabled={!selected||pending} onChange={()=>setPrimaryContext('selected_card')}/>Selected Card{!selected&&<small aria-hidden="true" className="context-unavailable">Unavailable</small>}</label>
    <label aria-disabled={!hasActiveDeck||pending}><input type="radio" name="primary-context" checked={primary==='active_deck'} disabled={!hasActiveDeck||pending} onChange={()=>setPrimaryContext('active_deck')}/>Active Deck{!hasActiveDeck&&<small aria-hidden="true" className="context-unavailable">Unavailable</small>}</label>
   </fieldset>
   {primary==='general'&&<p className="source-note">Start a new idea or ask a Pokémon question. Your selected card and active deck stay available when you switch back.</p>}
   {!selected&&<small>Select a card with “Ask About This Card” to use Selected Card.</small>}
   {!hasActiveDeck&&<small>{deck?.active?(deck.error?'Active Deck is unavailable. Reload the stored draft to use it.':deck.data?'Add cards in Deck Builder to use Active Deck.':'Loading Active Deck…'):'Open Deck Builder and add cards to use Active Deck. You can still ask a general question.'}</small>}
   <h2>Let’s talk Pokémon</h2><p>Explore ideas, compare cards, or talk through a plan.</p>
   <p className="source-note">Deck/collection read-only · Clear preferences can be remembered from chat with Undo · Completion may use one repair pass · Chat lasts only in this session.</p>
   <button disabled={pending} onClick={()=>{session.current=undefined;setTurns([]);setQuestion('');setError('')}}>New conversation</button>
   <ProfessorContext receipt={memoryReceipt} refreshKey={deck?.data?.revision} useMemory={useMemory} onUseMemory={value=>{setUseMemory(value);session.current=undefined}} onChanged={()=>{session.current=undefined}} pending={pending}/>
   {selected&&<div className="research-context">{selected.name} · {selected.printing} · {selected.variant}<button onClick={()=>select(null)}>Clear selected card</button></div>}
   {deck?.data&&<p className="research-context">Active deck: {deck.data.deck.name} · revision {deck.data.revision}</p>}
   {status?.model&&<p className="source-note">Configured: {status.provider} / {status.model}</p>}
   {status&&!status.available&&<p>Agent unavailable: {status.reason?.replace(/_/g,' ')}.</p>}
   {statusError&&<p role="alert">Agent status unavailable. Check the API and reload.</p>}
   {turns.map((t,i)=><section className="conversation-turn" key={i}><h3>You</h3><p>{t.question}</p><h3>PokéLab</h3>{t.contextKey!==contextKey&&<p className="source-note">Earlier snapshot — current context has changed.</p>}<AnswerView result={t.result}/><MemoryUsed memory={t.result.memory} cleared={t.result.memory_context_cleared}/></section>)}
   {pending&&<p role="status">Thinking with the submitted context…</p>}{error&&<p role="alert">{error}</p>}
   {primary&&<div className="agent-suggestions" aria-label="Suggested questions">{(primary==='selected_card'
    ?['What does this card do?','Why would I play this card?','How many copies should I run?','What decks use this card?','What are good alternatives?']
    :primary==='general'?['Build me a Pikachu deck','Help me choose a deck to play','How do I start playing Pokémon TCG?','Explain Pokémon TCG deckbuilding','What makes a good deck?']:['What is this deck trying to do?','What would you change?','What are my weakest cards?','How does this compare to the meta?','How do I pilot this deck?']).map(prompt=><button key={prompt} type="button" disabled={!ready} onClick={()=>void ask(prompt)}>{prompt}</button>)}</div>}
   <form onSubmit={e=>{e.preventDefault();void ask()}}><label htmlFor="conversation-question">Ask PokéLab</label><textarea id="conversation-question" maxLength={2000} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void ask()}}} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="What would you like to explore?"/><button disabled={!ready||!question.trim()}>Ask</button></form>
  </div>
 </aside>
}
