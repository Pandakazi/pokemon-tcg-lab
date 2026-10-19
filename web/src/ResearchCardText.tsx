import {useEffect,useRef,useState} from 'react'
import {AssociatedCardPreview,useCardPreview} from './AssociatedCardPreview'
import {loadDetail} from './api'

export type CardPrintingReference={printing:string;name:string;category?:string;trainer_type?:string;standard?:boolean;set_name?:string}
export type ResearchCard={id:string;name:string;printing:string;printedText?:string;candidates?:CardPrintingReference[];total?:number}
function CatalogCardName({card}:{card:ResearchCard}){
 const [printing,setPrinting]=useState(card.printing),[active,setActive]=useState(false),[image,setImage]=useState<string|null>(null)
 const candidate=card.candidates?.find(c=>c.printing===printing)
 useEffect(()=>{
  if(!active)return
  const controller=new AbortController();setImage(null)
  void loadDetail(printing,controller.signal).then(detail=>{if(!controller.signal.aborted)setImage(detail.card.image_url?.replace('/low.webp','/high.webp')||null)}).catch(()=>{})
  return()=>controller.abort()
 },[active,printing])
 const hover=useCardPreview(card.name,undefined,undefined,<>
  <p>Local card reference · preview printing {printing}</p>
  {(card.total||0)>1&&<label>Multiple printings match this name. Choose a printing:
   <select aria-label={`Preview printing for ${card.name}`} value={printing} onChange={e=>setPrinting(e.target.value)}>
    {card.candidates?.map(c=><option key={c.printing} value={c.printing}>{c.set_name||c.printing} · {c.printing}</option>)}
   </select>
  </label>}
  {card.total&&card.total>(card.candidates?.length||0)&&<small>Showing {card.candidates?.length} of {card.total} local printings.</small>}
  {candidate?.trainer_type&&<p>{candidate.trainer_type}</p>}
  {candidate?.standard===false&&<small>Not marked Standard legal in the local card data.</small>}
  {image?<img src={image} alt={`${card.name} card artwork`} onError={()=>setImage(null)}/>:<p>Image unavailable</p>}
 </>)
 return <><button className="associated-card-name" aria-describedby={hover.open?hover.tooltipId:undefined}
  onPointerEnter={e=>{setActive(true);hover.enter(e.currentTarget)}} onPointerLeave={hover.leave}
  onFocus={e=>{setActive(true);hover.show(e.currentTarget)}} onBlur={hover.leave}
  onClick={e=>{setActive(true);hover.show(e.currentTarget)}}>{card.name}</button>{hover.preview}</>
}
function ResearchCardName({card,inspect}:{card:ResearchCard;inspect:(id:string)=>void}) {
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
 if(card.candidates)return <CatalogCardName card={card}/>
 return <span onPointerEnter={preview} onFocusCapture={preview}><AssociatedCardPreview name={card.name} imageUrl={image} printedText={card.printedText} onClick={()=>inspect(card.id)}/></span>
}

export function ResearchCardText({text,cards,inspect}:{text:string;cards:ResearchCard[];inspect:(id:string)=>void}) {
 const unique=cards.filter((c,i)=>cards.findIndex(other=>other.name===c.name)===i).sort((a,b)=>b.name.length-a.name.length)
 if(!unique.length)return <>{text}</>
 const escaped=unique.map(c=>c.name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'))
 const pattern=new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join('|')})(?![\\p{L}\\p{N}])`,'giu')
 const nodes=[];let end=0
 for(const match of text.matchAll(pattern)){
  nodes.push(text.slice(end,match.index))
  const card=unique.find(c=>c.name.toLocaleLowerCase()===match[0].toLocaleLowerCase())!
  nodes.push(<ResearchCardName key={`${match.index}-${card.id}`} card={card} inspect={inspect}/>);end=match.index!+match[0].length
 }
 nodes.push(text.slice(end));return <>{nodes}</>
}
