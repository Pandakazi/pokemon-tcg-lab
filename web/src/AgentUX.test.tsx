import {useState} from 'react'
import {MemoryRouter} from 'react-router'
import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {Application} from './App'
import {CompetitiveProvider} from './Competitive'
import {WorkspacePanes,clampSplit} from './WorkspacePanes'

const card={id:'exact-2',name:'Exact Card',deck_identity:'outside-deck',category:'Trainer',effect:'Draw a card.',legal:{standard:true},ownership:{variant:'holo',quantity:0},set:{id:'fixture'}}
function setup(path='/deck-builder/cards/exact-2?variant=holo',empty=false){
 const calls:Record<string,unknown>[]=[]
 vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{
  let data:unknown
  if(url==='/api/v1/agent/status')data={available:true,provider:'gemini',model:'fixture'}
  else if(url==='/api/v1/deck-workspace')data={schema_version:2,defaults:{},revision:7,deck:{id:'d',name:'Preserved Deck',entries:empty?[]:[{identity:'other-card',printing_id:'other-1',variant:'normal',name:'Other Card',category:'Trainer',quantity:1,allocations:[],owned:null,presentation_available:true}],dirty:false},validation:{state:empty?'EMPTY':'IN_PROGRESS',total:empty?0:1,categories:{},reasons:[],unknown:[],limitations:[]},saved:[]}
  else if(url.startsWith('/api/v1/cards/'))data={card}
  else if(url==='/api/v1/agent/research'){calls.push(JSON.parse(init!.body as string));data={status:'answered',conversation_id:'a'.repeat(32),answer:{paragraphs:[{text:'Fixture answer',evidence:[]}],facts:[]}}}
  else return {ok:false,json:async()=>({})}
  return {ok:true,json:async()=>data}
 }))
 render(<MemoryRouter initialEntries={[path]}><CompetitiveProvider><Application/></CompetitiveProvider></MemoryRouter>)
 return calls
}
test('Ask about exact out-of-deck printing focuses card mode; chips and deck switch keep one conversation and both objects',async()=>{
 const calls=setup()
 fireEvent.click(await screen.findByRole('button',{name:'Ask About This Card'}))
 const input=screen.getByRole('textbox',{name:'Ask PokéLab'})
 await waitFor(()=>expect(input).toHaveFocus())
 expect(screen.getByRole('radio',{name:'Selected Card'})).toBeChecked()
 expect(screen.getByRole('radio',{name:'Active Deck'})).not.toBeChecked()
 expect(screen.getByLabelText('Suggested questions').querySelectorAll('button')).toHaveLength(5)
 await waitFor(()=>expect(screen.getByRole('button',{name:'What does this card do?'})).toBeEnabled())
 fireEvent.change(input,{target:{value:'Unsaved input'}})
 fireEvent.click(screen.getByRole('button',{name:'What does this card do?'}))
 await screen.findByText('Fixture answer')
 expect(calls[0]).toMatchObject({primary_context:'selected_card',printing:'exact-2',variant:'holo',include_deck:true,revision:7,question:'What does this card do?'})
 fireEvent.click(screen.getByRole('radio',{name:'Active Deck'}))
 expect(screen.getByRole('radio',{name:'Active Deck'})).toBeChecked()
 fireEvent.click(screen.getByRole('button',{name:'What would you change?'}))
 await waitFor(()=>expect(screen.getAllByText('Fixture answer')).toHaveLength(2))
 expect(calls[1]).toMatchObject({primary_context:'active_deck',printing:'exact-2',variant:'holo',conversation_id:'a'.repeat(32),include_deck:true})
 fireEvent.click(screen.getByRole('radio',{name:'Selected Card'}))
 expect(screen.getByRole('button',{name:'What does this card do?'})).toBeVisible()
 expect(screen.getAllByText('Fixture answer')).toHaveLength(2)
 expect(calls).toHaveLength(2)
})
test('Enter uses the same submit path; Shift+Enter and composition do not submit; whitespace is rejected',async()=>{
 const calls=setup('/')
 const input=screen.getByRole('textbox',{name:'Ask PokéLab'})
 await waitFor(()=>expect(screen.getByText('Configured: gemini / fixture')).toBeVisible())
 expect(screen.getByRole('radio',{name:'Selected Card'})).toBeDisabled()
 expect(screen.getByRole('radio',{name:'Active Deck'})).toBeDisabled()
 fireEvent.change(input,{target:{value:'  '}});fireEvent.keyDown(input,{key:'Enter'});expect(calls).toHaveLength(0)
 fireEvent.change(input,{target:{value:'A question'}})
 fireEvent.keyDown(input,{key:'Enter',shiftKey:true});expect(calls).toHaveLength(0)
 fireEvent.keyDown(input,{key:'Enter',isComposing:true});expect(calls).toHaveLength(0)
 fireEvent.keyDown(input,{key:'Enter'});await waitFor(()=>expect(calls).toHaveLength(1))
 expect(calls[0].question).toBe('A question')
})
test('split clamps widths, resets, persists, and collapse preserves mounted pane state',()=>{
 localStorage.clear()
 vi.stubGlobal('PointerEvent',MouseEvent)
 vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockReturnValue({width:900} as DOMRect)
 function Harness(){const [open,setOpen]=useState(true),[builder,setBuilder]=useState(true);return <WorkspacePanes deck={builder?<input aria-label="Deck state" defaultValue="retained"/>:undefined} agentOpen={open}><button onClick={()=>setOpen(v=>!v)}>Agent toggle</button><button onClick={()=>setBuilder(v=>!v)}>Navigate</button><input aria-label="Agent state" defaultValue="retained"/></WorkspacePanes>}
 const view=render(<Harness/>)
 const divider=screen.getByRole('separator')
 Object.assign(divider,{setPointerCapture:vi.fn(),hasPointerCapture:()=>true,releasePointerCapture:vi.fn()})
 fireEvent.pointerDown(divider,{button:0,pointerId:1,clientX:400});fireEvent.pointerMove(divider,{pointerId:1,clientX:490});fireEvent.pointerUp(divider,{pointerId:1})
 expect(Number(localStorage.getItem('pokelab.workspace-split.v1'))).toBeGreaterThan(310/640)
 fireEvent.keyDown(divider,{key:'ArrowRight'})
 expect(clampSplit(0,890)).toBeCloseTo(240/890)
 expect(clampSplit(1,890)).toBeCloseTo(1-240/890)
 fireEvent.doubleClick(divider);expect(divider).toHaveAttribute('aria-valuenow','48')
 fireEvent.change(screen.getByLabelText('Deck state'),{target:{value:'keep me'}})
 fireEvent.click(screen.getByRole('button',{name:'Collapse Active Deck'}));expect(screen.queryByRole('separator')).toBeNull()
 fireEvent.click(screen.getByRole('button',{name:'Expand Active Deck'}));expect(screen.getByLabelText('Deck state')).toHaveValue('keep me')
 fireEvent.click(screen.getByText('Agent toggle'));expect(screen.queryByRole('separator')).toBeNull()
 fireEvent.click(screen.getByText('Agent toggle'));expect(screen.getByLabelText('Agent state')).toHaveValue('retained')
 fireEvent.change(screen.getByLabelText('Agent state'),{target:{value:'conversation survives navigation'}})
 fireEvent.click(screen.getByText('Navigate'));expect(screen.getByLabelText('Agent state')).toHaveValue('conversation survives navigation')
 fireEvent.click(screen.getByText('Navigate'));expect(screen.getByLabelText('Agent state')).toHaveValue('conversation survives navigation')
 fireEvent.keyDown(screen.getByRole('separator'),{key:'ArrowRight'});const saved=localStorage.getItem('pokelab.workspace-split.v1')
 view.unmount();render(<Harness/>);expect(screen.getByRole('separator')).toHaveAttribute('aria-valuenow',String(Math.round(Number(saved)*100)))
})

test('Ask anything detaches both objects for a new idea and preserves them and the conversation for switching back',async()=>{
 const calls=setup()
 fireEvent.click(await screen.findByRole('button',{name:'Ask About This Card'}))
 await waitFor(()=>expect(screen.getByRole('radio',{name:'Active Deck'})).toBeEnabled())
 fireEvent.click(screen.getByRole('radio',{name:'Ask anything'}))
 fireEvent.click(screen.getByRole('button',{name:'Build me a Pikachu deck'}))
 await screen.findByText('Fixture answer')
 expect(calls[0]).toMatchObject({primary_context:'general',question:'Build me a Pikachu deck',include_deck:false})
 expect(calls[0]).not.toHaveProperty('printing');expect(calls[0]).not.toHaveProperty('revision')
 fireEvent.click(screen.getByRole('radio',{name:'Selected Card'}))
 fireEvent.click(screen.getByRole('button',{name:'What does this card do?'}))
 await waitFor(()=>expect(calls).toHaveLength(2))
 expect(calls[1]).toMatchObject({primary_context:'selected_card',printing:'exact-2',variant:'holo',include_deck:true,conversation_id:'a'.repeat(32)})
})
test('standalone Agent resizes, resets and remembers its width',()=>{
 localStorage.removeItem('pokelab.agent-width.v1')
 const view=render(<WorkspacePanes agentOpen><input aria-label="General question"/></WorkspacePanes>)
 const divider=screen.getByRole('separator',{name:'Resize Agent'})
 fireEvent.keyDown(divider,{key:'ArrowLeft'})
 expect(divider).toHaveAttribute('aria-valuenow','360')
 expect(localStorage.getItem('pokelab.agent-width.v1')).toBe('360')
 view.unmount();render(<WorkspacePanes agentOpen><input aria-label="General question"/></WorkspacePanes>)
 expect(screen.getByRole('separator')).toHaveAttribute('aria-valuenow','360')
 fireEvent.doubleClick(screen.getByRole('separator'));expect(screen.getByRole('separator')).toHaveAttribute('aria-valuenow','340')
})

test('unavailable card and empty deck contexts are labelled, disabled, and become available after selecting a card',async()=>{
 const calls=setup('/deck-builder/cards/exact-2?variant=holo',true)
 await screen.findByRole('button',{name:'Ask About This Card'})
 await screen.findByText('Add cards in Deck Builder to use Active Deck.')
 const selected=screen.getByRole('radio',{name:'Selected Card'}),active=screen.getByRole('radio',{name:'Active Deck'})
 for(const radio of [selected,active]){
  expect(radio).toBeDisabled()
  expect(radio.closest('label')).toHaveAttribute('aria-disabled','true')
  expect(radio.closest('label')).toHaveTextContent('Unavailable')
  fireEvent.click(radio)
 }
 expect(screen.getByRole('radio',{name:'Ask anything'})).toBeChecked()
 fireEvent.click(screen.getByRole('button',{name:'Ask About This Card'}))
 expect(selected).toBeEnabled();expect(selected).toBeChecked()
 expect(selected.closest('label')).toHaveAttribute('aria-disabled','false')
 expect(selected.closest('label')).not.toHaveTextContent('Unavailable')
 expect(active).toBeDisabled()
 await waitFor(()=>expect(screen.getByRole('button',{name:'What does this card do?'})).toBeEnabled())
 fireEvent.click(screen.getByRole('button',{name:'What does this card do?'}))
 await waitFor(()=>expect(calls).toHaveLength(1))
 expect(calls[0]).toMatchObject({primary_context:'selected_card',printing:'exact-2',include_deck:false})
})
