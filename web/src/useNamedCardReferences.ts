import {useEffect,useState} from 'react'
import {useDeck} from './DeckBuilder'
import type {ResearchCard,CardPrintingReference} from './ResearchCardText'

// Display-only catalog lookup. It never calls the Agent or attaches new evidence.
export function useNamedCardReferences(text:string,printings:string[]=[]){
 const deck=useDeck(),printingKey=printings.join("|")
 const [cards,setCards]=useState<ResearchCard[]>([])
 useEffect(()=>{
  setCards([])
  if(!text.trim())return
  const controller=new AbortController()
  void fetch('/api/v1/card-name-references',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,body:JSON.stringify({text:text.slice(0,24000),printings:printingKey?printingKey.split("|"):[]})})
   .then(async response=>{if(!response.ok)throw new Error();return response.json()})
   .then(result=>{
    if(controller.signal.aborted||!Array.isArray(result.references))return
    setCards(result.references.flatMap((ref:{name?:unknown;candidates?:unknown;total?:number;resolution?:string})=>{
     if(typeof ref.name!=='string'||!Array.isArray(ref.candidates))return []
     const candidates:CardPrintingReference[]=ref.candidates.filter((c):c is CardPrintingReference=>typeof c?.printing==='string'&&typeof c?.name==='string')
     return [{id:`catalog:${ref.name}`,name:ref.name,printing:candidates.length===1?candidates[0].printing:'',candidates,total:ref.total,resolution:ref.resolution}]
    }))
   }).catch(()=>{/* Existing evidence previews remain usable if the cache is unavailable. */})
  return()=>controller.abort()
 },[text,printingKey,deck?.data?.revision])
 return cards
}
