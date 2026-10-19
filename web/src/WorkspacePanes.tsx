import {useEffect,useLayoutEffect,useRef,useState,type ReactNode} from 'react'

const DEFAULT=310/640,KEY='pokelab.workspace-split.v1'
export function clampSplit(ratio:number,width:number){return Math.max(240/width,Math.min(1-240/width,ratio))}
export function WorkspacePanes({deck,agentOpen,onAgentOpenChange,children}:{deck?:ReactNode;agentOpen:boolean;onAgentOpenChange?:(open:boolean)=>void;children:ReactNode}){
 const [split,setSplit]=useState(()=>{try{const value=Number(localStorage.getItem(KEY));return value>=.1&&value<=.9?value:DEFAULT}catch{return DEFAULT}})
 const [deckOpen,setDeckOpen]=useState(true)
 const [agentWidth,setAgentWidth]=useState(()=>{try{const value=Number(localStorage.getItem('pokelab.agent-width.v1'));return value>=240&&value<=700?value:340}catch{return 340}})
 const [width,setWidth]=useState(640)
 const root=useRef<HTMLDivElement>(null),drag=useRef<{x:number;ratio:number;width:number;id:number}|null>(null)
 const expanded=!!deck&&deckOpen&&agentOpen
 useLayoutEffect(()=>{
  if(!expanded||!root.current)return
  const measure=()=>{const size=root.current!.getBoundingClientRect().width-10;if(size>=480)setWidth(size)}
  measure();const observer=new ResizeObserver(measure);observer.observe(root.current)
  return()=>observer.disconnect()
 },[expanded])
 useEffect(()=>{try{localStorage.setItem(KEY,String(split))}catch{/* Storage is optional. */}},[split])
 useEffect(()=>{try{localStorage.setItem('pokelab.agent-width.v1',String(agentWidth))}catch{/* Storage is optional. */}},[agentWidth])
 const ratio=clampSplit(split,width)
 const change=(value:number)=>setSplit(clampSplit(value,width))
 const standalone=!deck
 const resizeAgent=(value:number)=>setAgentWidth(Math.max(240,Math.min(Math.min(700,Math.max(240,window.innerWidth-240)),value)))
 const reset=()=>standalone?setAgentWidth(340):setSplit(DEFAULT)
 return <div ref={root} style={standalone?{width:agentOpen?agentWidth+10:44}:undefined} className={`workspace-panes ${standalone?'agent-only':!deckOpen&&!agentOpen?'both-collapsed':''}`}>
  <div hidden={!deck} className={`workspace-deck ${deckOpen?'':'closed'}`} style={{flex:expanded?`${ratio} 1 0`:'1 1 0'}}>
   <button aria-expanded={deckOpen} onClick={()=>setDeckOpen(v=>!v)}>{deckOpen?'Collapse Active Deck':'Expand Active Deck'}</button>
   <div className="workspace-deck-content" hidden={!deckOpen}>{deck}</div>
  </div>
  {(expanded||standalone&&agentOpen)&&<div role="separator" aria-label={standalone?'Resize Agent':'Resize Active Deck and Agent'} aria-orientation="vertical" aria-valuenow={standalone?agentWidth:Math.round(ratio*100)} aria-valuemin={standalone?240:Math.round(240/width*100)} aria-valuemax={standalone?700:Math.round((1-240/width)*100)} tabIndex={0} className="pane-divider"
   onDoubleClick={reset}
   onKeyDown={e=>{if(['ArrowLeft','ArrowRight','Home'].includes(e.key)){e.preventDefault();if(e.key==='Home')reset();else if(standalone)resizeAgent(agentWidth+(e.key==='ArrowLeft'?20:-20));else change(ratio+(e.key==='ArrowLeft'?-.025:.025))}}}
   onPointerDown={e=>{if(e.button!==0)return;e.preventDefault();e.currentTarget.setPointerCapture(e.pointerId);drag.current={x:e.clientX,ratio:standalone?agentWidth:ratio,width,id:e.pointerId}}}
   onPointerMove={e=>{const start=drag.current;if(!start||start.id!==e.pointerId)return
    if(standalone){const next=start.ratio+start.x-e.clientX;if(next<96&&onAgentOpenChange){drag.current=null;onAgentOpenChange(false)}else resizeAgent(next);return}
    const next=start.ratio*start.width+e.clientX-start.x
    if(next<96){drag.current=null;setDeckOpen(false)}else if(start.width-next<96&&onAgentOpenChange){drag.current=null;onAgentOpenChange(false)}else setSplit(clampSplit(next/start.width,start.width))
   }}
   onPointerUp={e=>{drag.current=null;if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId)}}
   onPointerCancel={()=>{drag.current=null}} onLostPointerCapture={()=>{drag.current=null}}/>}
  <div className={`workspace-agent ${agentOpen?'':'closed'}`} style={{flex:expanded?`${1-ratio} 1 0`:'1 1 0'}}>{children}</div>
 </div>
}
