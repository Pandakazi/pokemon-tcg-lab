import {MemoryRouter} from 'react-router'
import {render,screen,fireEvent,waitFor,within} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {Application} from './App'
import {CompetitiveProvider} from './Competitive'

function setup(replies:any[]){
 const research:any[]=[],changes:any[]=[]
 const memory={status:'available',epoch:1,enabled:true,deck_enabled:true,deck:null,entries:[]}
 vi.stubGlobal('fetch',vi.fn(async(url:string,options?:RequestInit)=>{
  if(url==='/api/v1/agent/status')return {ok:true,json:async()=>({available:true,provider:'fixture',model:'offline'})}
  if(url==='/api/v1/professor/context'){
   if(options?.method==='POST'){changes.push(JSON.parse(options.body as string));memory.epoch++}
   return {ok:true,json:async()=>options?.method==='POST'?{context:memory}:memory}
  }
  if(url==='/api/v1/agent/research'){
   research.push(JSON.parse(options!.body as string));const value=replies[research.length-1]
   return {ok:true,json:async()=>value}
  }
  return {ok:false,status:503,json:async()=>({})}
 }))
 render(<MemoryRouter><CompetitiveProvider><Application/></CompetitiveProvider></MemoryRouter>)
 return {research,changes,agent:within(screen.getByRole('complementary',{name:/Pok.Lab Agent/}))}
}
async function ask(text:string){
 fireEvent.change(screen.getByRole('textbox',{name:/Ask Pok.Lab/}),{target:{value:text}})
 const button=screen.getByRole('button',{name:/^Ask$/})
 await waitFor(()=>expect(button).toBeEnabled());fireEvent.click(button)
}
const answer=(text:string,extra:any={})=>({status:'answered',conversation_id:'a'.repeat(32),answer:{paragraphs:[{text,evidence:[]}],facts:[]},...extra})

test('inferred confirmation continues through ordinary chat without configuration fields',async()=>{
 const {research,agent}=setup([
  answer('Would you like me to remember this tentative preference? Reply yes or no.',{memory_pending:{reason:'confirm'}}),
  answer('Remembered. You can Undo below.',{memory_receipt:{action:'save',id:'m1',version:1,epoch:1,text:'Prefer control decks.',scope:'global'}}),
 ])
 await ask('Maybe I generally prefer control decks.')
 await agent.findByText(/Reply yes or no/)
 expect(agent.queryByRole('textbox',{name:'Memory topic'})).toBeNull()
 expect(agent.queryByRole('combobox',{name:'Memory kind'})).toBeNull()
 await ask('Yes please.')
 await agent.findByRole('button',{name:'Undo'})
 expect(research).toHaveLength(2)
 expect(research[1]).toMatchObject({question:'Yes please.',conversation_id:'a'.repeat(32)})
 expect(research[1]).not.toHaveProperty('history')
})

test('mixed answer and Remembered receipt both display and Undo is a local memory request',async()=>{
 const {research,changes,agent}=setup([answer('Here is the requested setup explanation.',{memory_receipt:{action:'save',id:'m1',version:1,epoch:1,text:'I generally prefer control decks.',scope:'global'}})])
 await ask('I generally prefer control decks. Explain setup.')
 await agent.findByText('Here is the requested setup explanation.')
 const undo=await agent.findByRole('button',{name:'Undo'})
 await waitFor(()=>expect(undo).toBeEnabled());fireEvent.click(undo)
 await waitFor(()=>expect(changes).toHaveLength(1))
 expect(changes[0]).toMatchObject({action:'undo',id:'m1',version:1,epoch:1,scope:'global'})
 expect(research).toHaveLength(1)
})

test('targeted Forget response has a natural receipt without Remembered text',async()=>{
 const {research,agent}=setup([answer('Forgotten for future model context.',{memory_receipt:{action:'forget',id:'m1',version:2,epoch:1,scope:'global'}})])
 await ask('Forget my control preference.')
 await agent.findByRole('button',{name:'Undo'})
 expect(agent.getAllByText('Forgotten for future model context.')).toHaveLength(2)
 expect(agent.queryByText(/Remembered:/)).toBeNull()
 expect(research).toHaveLength(1)
})
