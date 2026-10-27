import {render,screen,fireEvent,waitFor,within} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {ProfessorContext,MemoryUsed} from './ProfessorContext'

function setup(receipt?:any){
 let state:any={status:'available',epoch:1,enabled:true,deck_enabled:true,deck:{id:'deck-a',name:'Deck A',revision:7,has_saved:true},entries:[]}
 const commands:any[]=[]
 const fetch=vi.fn(async(url:string,options?:RequestInit)=>{
  if(options?.method==='POST'){
   const command=JSON.parse(options.body as string);commands.push(command)
   if(command.action==='save')state.entries=[{...command,id:'saved-id',version:1,deck:command.scope==='deck'?'deck-a':'',status:'active',origin:command.origin,updated:'today',source:{evidence_status:command.kind==='hypothesis'?'hypothesis':'user_stated'}}]
   if(command.action==='edit')state.entries=[{...state.entries[0],text:command.text}]
   if(command.action==='forget'||command.action==='undo')state.entries=[]
   if(command.action==='enable')state.enabled=command.enabled
   state={...state,epoch:state.epoch+1}
   return {ok:true,json:async()=>({context:structuredClone(state),receipt:{}})}
  }
  return {ok:true,json:async()=>structuredClone(state)}
 })
 vi.stubGlobal('fetch',fetch)
 const onChanged=vi.fn(),onUseMemory=vi.fn()
 render(<ProfessorContext receipt={receipt} useMemory onUseMemory={onUseMemory} onChanged={onChanged}/>)
 fireEvent.click(screen.getByText('Professor context',{selector:'summary'}))
 return {commands,fetch,onChanged,onUseMemory}
}

test('curated UI saves, inspects, edits and forgets deck context with exact anchor and receipt',async()=>{
 const {commands,onChanged}=setup()
 fireEvent.click(await screen.findByText('Manual context tools',{selector:'summary'}))
 await screen.findByRole('combobox',{name:'Memory scope'})
 expect(screen.getByText(/Relevant memory is sent/)).toBeVisible()
 fireEvent.change(screen.getByRole('combobox',{name:'Memory scope'}),{target:{value:'deck'}})
 fireEvent.change(screen.getByRole('textbox',{name:'Memory topic'}),{target:{value:'plan'}})
 fireEvent.change(screen.getByRole('textbox',{name:'Memory text'}),{target:{value:'Keep a defensive plan'}})
 fireEvent.click(screen.getByRole('button',{name:'Save context'}))
 await screen.findByRole('button',{name:'Edit memory'})
 expect(commands[0]).toMatchObject({action:'save',scope:'deck',deck_id:'deck-a',revision:7,text:'Keep a defensive plan'})
 expect(screen.getByText('Keep a defensive plan',{selector:'p'})).toBeVisible()
 fireEvent.click(screen.getByRole('button',{name:'Edit memory'}))
 fireEvent.change(screen.getByRole('textbox',{name:'Memory text'}),{target:{value:'Use a faster plan'}})
 fireEvent.click(screen.getByRole('button',{name:'Save context'}))
 await screen.findByText('Use a faster plan',{selector:'p'})
 expect(commands[1]).toMatchObject({action:'edit',id:'saved-id',version:1,scope:'deck',deck_id:'deck-a'})
 fireEvent.click(screen.getByRole('button',{name:'Forget memory'}))
 await waitFor(()=>expect(screen.queryByRole('button',{name:'Forget memory'})).toBeNull())
 expect(screen.getByRole('status')).toHaveTextContent('Forgotten for future model context')
 expect(onChanged).toHaveBeenCalledTimes(3)
})

test('inferred suggestion requires visible confirmation, and disable is distinct from forgetting',async()=>{
 const {commands,onUseMemory}=setup()
 fireEvent.click(await screen.findByText('Manual context tools',{selector:'summary'}))
 await screen.findByRole('combobox',{name:'Memory kind'})
 fireEvent.change(screen.getByRole('combobox',{name:'Memory kind'}),{target:{value:'hypothesis'}})
 fireEvent.change(screen.getByRole('textbox',{name:'Memory text'}),{target:{value:'Test the suggested combo'}})
 expect(screen.getByRole('button',{name:'Save context'})).toBeDisabled()
 fireEvent.click(screen.getByRole('checkbox',{name:'I confirm saving this suggestion as unverified context'}))
 fireEvent.click(screen.getByRole('button',{name:'Save context'}))
 await screen.findByRole('button',{name:'Forget memory'})
 expect(commands[0]).toMatchObject({confirmed:true,origin:'user_confirmed_suggestion',kind:'hypothesis'})
 fireEvent.click(screen.getByRole('checkbox',{name:'Enable remembered context'}))
 await waitFor(()=>expect(commands[1]).toMatchObject({action:'enable',enabled:false}))
 expect(screen.getByRole('button',{name:'Forget memory'})).toBeVisible()
 fireEvent.click(screen.getByRole('checkbox',{name:'Use memory for this chat'}))
 expect(onUseMemory).toHaveBeenCalledWith(false)
})

test('automatic Remembered notice has version-checked Undo independent of provider calls',async()=>{
 const {commands,fetch}=setup({id:'automatic-id',epoch:1,version:1,action:'save',text:'I prefer control',scope:'global'})
 const undo=await screen.findByRole('button',{name:'Undo'})
 await waitFor(()=>expect(undo).toBeEnabled())
 expect(screen.getByRole('status')).toHaveTextContent('Remembered: I prefer control')
 fireEvent.click(undo)
 await waitFor(()=>expect(screen.queryByRole('button',{name:'Undo'})).toBeNull())
 expect(commands[0]).toEqual({action:'undo',epoch:1,id:'automatic-id',version:1,scope:'global'})
 expect(fetch.mock.calls.every(([url])=>url==='/api/v1/professor/context')).toBe(true)
})

test('Memory used displays provenance and exclusion without claiming verified facts',()=>{
 render(<MemoryUsed cleared memory={{status:'available',entries:[{id:'m',version:1,scope:'deck',topic:'plan',kind:'hypothesis',strength:'soft',text:'Maybe test the engine',origin:'user_confirmed_suggestion',updated:'today',source:{}}],omitted:2,overridden:['old']}}/>)
 fireEvent.click(screen.getByText('Memory used (1)',{selector:'summary'}))
 expect(screen.getByText(/User-confirmed suggestion, not a verified fact/)).toBeVisible()
 expect(screen.getByText(/Earlier model context was cleared/)).toBeVisible()
 expect(screen.getByText(/2 optional memories/)).toBeVisible()
})

test('Forget receipt offers explicit Undo without labeling it Remembered',async()=>{
 const {commands}=setup({id:'forgotten-id',epoch:1,version:2,action:'forget',scope:'global'})
 const undo=await screen.findByRole('button',{name:'Undo'})
 await waitFor(()=>expect(undo).toBeEnabled())
 expect(screen.getByRole('status')).toHaveTextContent('Forgotten for future model context.')
 expect(screen.getByRole('status')).not.toHaveTextContent('Remembered')
 fireEvent.click(undo)
 await waitFor(()=>expect(commands[0]).toMatchObject({action:'undo',id:'forgotten-id',version:2,epoch:1}))
})

test('normal chat use needs no visible Topic or Kind configuration',async()=>{
 setup()
 await screen.findByText('Manual context tools',{selector:'summary'})
 expect(screen.queryByRole('textbox',{name:'Memory topic'})).toBeNull()
 expect(screen.queryByRole('combobox',{name:'Memory kind'})).toBeNull()
 expect(screen.getByText(/This panel is optional/)).toBeVisible()
})
