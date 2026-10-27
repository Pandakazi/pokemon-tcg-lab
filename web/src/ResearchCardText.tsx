import {printingLabel} from './PrintingLabel'
import {useEffect,useRef,useState} from 'react'
import {AssociatedCardPreview,useCardPreview} from './AssociatedCardPreview'
import {loadDetail} from './api'

export type CardPrintingReference={printing:string;name:string;category?:string;trainer_type?:string;standard?:boolean;set_name?:string;collector_number?:string|number}
export type ResearchCard={id:string;name:string;printing:string;printedText?:string;candidates?:CardPrintingReference[];total?:number;resolution?:string}
function CatalogCardName({card,label}:{card:ResearchCard;label:string}){
 const [printing,setPrinting]=useState(card.printing),[active,setActive]=useState(false),[image,setImage]=useState<string|null>(null)
 const candidate=card.candidates?.find(c=>c.printing===printing)
 useEffect(()=>{
  if(!active||!printing)return
  const controller=new AbortController();setImage(null)
  void loadDetail(printing,controller.signal).then(detail=>{if(!controller.signal.aborted)setImage(detail.card.image_url?.replace('/low.webp','/high.webp')||null)}).catch(()=>{})
  return()=>controller.abort()
 },[active,printing])
 const hover=useCardPreview(card.name,undefined,undefined,<>
  <p>{card.resolution==='active_deck'?'Active deck':'Local card reference'} — {candidate?printingLabel(candidate):'exact printing unresolved; choose a printing'}</p>
  {(card.total||0)>1&&<label>Multiple printings match this name. Choose a printing:
   <select aria-label={`Preview printing for ${card.name}`} value={printing} onChange={e=>setPrinting(e.target.value)}>
    <option value="" disabled>Choose an exact printing</option>
    {card.candidates?.map(c=><option key={c.printing} value={c.printing}>{printingLabel(c)}</option>)}
   </select>
  </label>}
  {card.total&&card.total>(card.candidates?.length||0)&&<small>Showing {card.candidates?.length} of {card.total} local printings.</small>}
  {candidate?.trainer_type&&<p>{candidate.trainer_type}</p>}
  {candidate?.standard===false&&<small>Not marked Standard legal in the local card data.</small>}
  {candidate&&candidate.standard==null&&<small>Standard legality is unknown.</small>}
  {image?<img src={image} alt={`${card.name} card artwork`} onError={()=>setImage(null)}/>:<p>Image unavailable</p>}
 </>)
 return <><button className="associated-card-name" aria-describedby={hover.open?hover.tooltipId:undefined}
  onPointerEnter={e=>{setActive(true);hover.enter(e.currentTarget)}} onPointerLeave={hover.leave}
  onFocus={e=>{setActive(true);hover.show(e.currentTarget)}} onBlur={hover.leave}
  onClick={e=>{setActive(true);hover.show(e.currentTarget)}}>{label}</button>{hover.preview}</>
}
function ResearchCardName({card,inspect,label}:{card:ResearchCard;inspect:(id:string)=>void;label:string}) {
 const [image,setImage]=useState<string|null>(null)
 const request=useRef<AbortController|null>(null)
 useEffect(()=>()=>request.current?.abort(),[])
 const preview=()=>{
  if(card.printedText)return
  if(request.current)return
  const controller=new AbortController();request.current=controller
  // Artwork lookup only, using the exact printing in the submitted evidence.
  // No competitive request, context mutation, or research submission.
  void loadDetail(card.printing,controller.signal).then(detail=>{
   if(!controller.signal.aborted)setImage(detail.card.image_url?.replace('/low.webp','/high.webp')||null)
  }).catch(()=>{/* Shared preview retains its accessible unavailable state. */})
 }
 if(card.candidates){
  if(!card.candidates.length)return <span title="Exact Standard-legal printing is unresolved in the local card data.">{label}<small> (Standard legality unresolved)</small></span>
  return <CatalogCardName card={card} label={label}/>
 }
 return <span onPointerEnter={preview} onFocusCapture={preview}><AssociatedCardPreview name={card.name} label={label} imageUrl={image} printedText={card.printedText} onClick={()=>inspect(card.id)}/></span>
}

export function ResearchCardText({text,cards,inspect}:{text:string;cards:ResearchCard[];inspect:(id:string)=>void}) {
 const names=[...new Set(cards.map(c=>c.name.toLocaleLowerCase()))]
 const unique=names.map(name=>{
  const group=cards.filter(c=>c.name.toLocaleLowerCase()===name),catalog=group.find(c=>c.candidates)
  if(catalog)return catalog
  const printings=[...new Set(group.filter(c=>!c.printedText).map(c=>c.printing))]
  return printings.length>1?{...group[0],printing:'',candidates:printings.map(printing=>({printing,name:group[0].name})),total:printings.length}:group[0]
 }).sort((a,b)=>b.name.length-a.name.length)
 if(!unique.length)return <>{text}</>
 const escaped=unique.map(c=>c.name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'))
 const pattern=new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join('|')})(?![\\p{L}\\p{N}])`,'giu')
 const nodes=[];let end=0
 for(const match of text.matchAll(pattern)){
  const matched=unique.find(c=>c.name.toLocaleLowerCase()===match[0].toLocaleLowerCase())!
  // Common words need a card-use context or an explicit local printing ID.
  if(['will','judge','switch','copycat','boss','energy','item','stadium','supporter'].includes(matched.name.toLowerCase())&&
   !/(?:card|supporter|trainer|play|playing|use|using|add|include|remove)\s+$/i.test(text.slice(0,match.index))&&
   !matched.candidates?.some(c=>text.slice(match.index!+match[0].length).trimStart().startsWith(`(${c.printing})`)))continue
  nodes.push(text.slice(end,match.index))
  let card=matched
  const explicit=card.candidates?.find(c=>text.slice(match.index!+match[0].length).trimStart().startsWith(`(${c.printing})`))
  if(explicit)card={...card,printing:explicit.printing,candidates:[explicit],total:1}
  nodes.push(<ResearchCardName key={`${match.index}-${card.id}-${card.printing}-${card.candidates?.map(c=>c.printing).join("|")}`} card={card} inspect={inspect} label={match[0]}/>);end=match.index!+match[0].length
 }
 nodes.push(text.slice(end));return <>{nodes}</>
}
