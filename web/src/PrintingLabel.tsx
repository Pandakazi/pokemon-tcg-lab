import {useEffect,useState} from 'react'
import {finishLabel} from './api'

export type PrintingMetadata={set_name?:string|null;collector_number?:string|number|null}
export function printingLabel(metadata:PrintingMetadata){
 const set=metadata.set_name?.trim()||'Set unavailable'
 const number=metadata.collector_number
 return `${set} ${number!==undefined&&number!==null&&String(number).trim()?`#${number}`:'(number unavailable)'}`
}

// Labels are presentation only. The enclosing link retains its exact ID/finish.
export function PrintingLabel({printing,set_name,collector_number,variant,quantity}:{printing:string;variant?:string;quantity?:number}&PrintingMetadata){
 const [loaded,setLoaded]=useState<(PrintingMetadata&{printing:string})|null>(null)
 useEffect(()=>{
  setLoaded(null)
  if(set_name&&collector_number!==undefined&&collector_number!==null)return
  const controller=new AbortController()
  void fetch(`/api/v1/cards/${encodeURIComponent(printing)}`,{signal:controller.signal})
   .then(async r=>{if(!r.ok)throw new Error();return r.json()})
   .then(data=>{if(!controller.signal.aborted&&data.card?.id===printing)setLoaded({printing,set_name:data.card.set?.name,collector_number:data.card.localId})})
   .catch(()=>{/* Missing source metadata stays explicit; never infer from the ID. */})
  return()=>controller.abort()
 },[printing,set_name,collector_number])
 const current=loaded?.printing===printing?loaded:null
 const metadata={set_name:set_name||current?.set_name,collector_number:collector_number??current?.collector_number}
 return <>{printingLabel(metadata)}{variant?` \u00b7 ${finishLabel(variant)}`:''}{quantity!==undefined?` \u00d7${quantity}`:''}</>
}
