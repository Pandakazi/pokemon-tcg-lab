import {MemoryRouter} from 'react-router'
import {render,screen,fireEvent,waitFor,within} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {Application} from './App'
import {CompetitiveProvider} from './Competitive'

const owned={functional_id:'f',library_id:'l',variant:'normal',quantity:2,functional_total:2,library_total:2}
const card={id:'test-1',name:'Example Card',deck_identity:'f',category:'Trainer',localId:'1',set:{id:'test'},effect:'Draw a card.',legal:{standard:true},ownership:owned,image_url:'/art/low.webp',legality_provenance:{source:'TCGdex',checked_at:'today'}}
const other={...card,id:'test-2',ownership:{...owned,variant:'reverse'}}
function setup(){
 const fetch=vi.fn(async(url:string,init?:RequestInit)=>{
  let result:unknown
  if(url==='/api/v1/agent/status')result={version:'pokelab-research-v1',available:true,provider:'gemini',model:'fixture'}
  else if(url==='/api/v1/deck-workspace')result={schema_version:2,revision:1,defaults:{},deck:{id:'d',name:'Draft',entries:[],dirty:false},validation:{state:'EMPTY',total:0,categories:{},reasons:[],unknown:[],limitations:[]},saved:[]}
  else if(url.includes('/variations'))result={cards:[card,other],unassigned:[],page:1,page_size:50,total:2,next_page:null}
  else if(url.startsWith('/api/v1/collection/')&&init)result={...owned,quantity:3,functional_total:3,library_total:3}
  else if(url.startsWith('/api/v1/cards/'))result={card:url.includes('test-2')?other:card,source:'TCGdex',checked_at:'today',fetched_at:'today'}
  else if(url==='/api/v1/agent/research'){
   const body=JSON.parse(init!.body as string)
   result=body.scope==='conversation'?{status:'answered',conversation_id:'a'.repeat(32),answer:{paragraphs:[{text:'About this exact card.',evidence:[]}],facts:[]}}:{status:'answered',answer:{outcome:'answered',facts:[],interpretation:[],limitations:[]}}
  }else return {ok:false,status:503,json:async()=>({})}
  return {ok:true,json:async()=>result}
 })
 vi.stubGlobal('fetch',fetch)
 render(<MemoryRouter initialEntries={['/cards/test-1?variant=normal']}><CompetitiveProvider><Application/></CompetitiveProvider></MemoryRouter>)
 return fetch
}

test('information defaults, tabs swap in place, keyboard navigation and exact variation inspection',async()=>{
 const fetch=setup()
 await screen.findByRole('heading',{name:card.name})
 expect(screen.getByText('Add to collection')).toBeVisible()
 expect(screen.getByRole('tab',{name:'Card Info'})).toHaveAttribute('aria-selected','true')
 expect(screen.getByRole('tabpanel',{name:'Card Info'})).toHaveTextContent('Draw a card.')
 expect(fetch.mock.calls.some(([url])=>url.includes('/variations'))).toBe(false)
 fireEvent.keyDown(screen.getByRole('tab',{name:'Card Info'}),{key:'ArrowRight'})
 const variations=screen.getByRole('tabpanel',{name:'Variations'})
 expect(variations.closest('.detail-info-panel')).not.toBeNull()
 expect(screen.queryByRole('tabpanel',{name:'Card Info'})).toBeNull()
 expect(await within(variations).findByRole('link',{name:'Inspect test-2 reverse'})).toBeVisible()
 expect(fetch.mock.calls.find(([url])=>url.includes('/variations'))![0]).toContain('scope=family')
 fireEvent.keyDown(screen.getByRole('tab',{name:'Variations'}),{key:'Home'})
 expect(screen.getByRole('tabpanel',{name:'Card Info'})).toBeVisible()
 fireEvent.click(screen.getByRole('tab',{name:'Variations'}))
 fireEvent.click(await screen.findByRole('link',{name:'Inspect test-2 reverse'}))
 await screen.findByRole('button',{name:'Enlarge Example Card test-2'})
 expect(screen.getByRole('tab',{name:'Card Info'})).toHaveAttribute('aria-selected','true')
 expect(screen.getByLabelText('Exact variation owned')).toHaveTextContent('2')
 expect(fetch.mock.calls.some(([,init])=>!!init?.method)).toBe(false)
})

test('relocated actions select different workflows, focus the question and preserve the conversation',async()=>{
 const fetch=setup()
 const ask=await screen.findByRole('button',{name:'Ask About This Card'})
 expect(ask.closest('.detail-art')).not.toBeNull()
 expect(screen.getByRole('button',{name:'Find Similar Cards'}).closest('.detail-art')).not.toBeNull()
 fireEvent.click(ask)
 const conversation=screen.getByRole('textbox',{name:'Ask PokéLab'})
 await waitFor(()=>expect(conversation).toHaveFocus())
 fireEvent.change(conversation,{target:{value:'Explain this exact card.'}})
 fireEvent.click(screen.getByRole('button',{name:'Ask'}))
 await screen.findByText('About this exact card.')
 const first=JSON.parse(fetch.mock.calls.find(([url])=>url==='/api/v1/agent/research')![1]!.body as string)
 expect(first).toMatchObject({scope:'conversation',printing:'test-1',variant:'normal',include_deck:false})
 fireEvent.click(screen.getByRole('button',{name:'Find Similar Cards'}))
 const question=screen.getByRole('textbox',{name:'Question about the Standard card pool'})
 await waitFor(()=>expect(question).toHaveFocus())
 fireEvent.change(question,{target:{value:'Find mechanically related cards.'}})
 await waitFor(()=>expect(screen.getByRole('button',{name:'Ask'})).toBeEnabled())
 fireEvent.click(screen.getByRole('button',{name:'Ask'}))
 await waitFor(()=>expect(fetch.mock.calls.filter(([url])=>url==='/api/v1/agent/research')).toHaveLength(2))
 const second=JSON.parse(fetch.mock.calls.filter(([url])=>url==='/api/v1/agent/research')[1][1]!.body as string)
 expect(second).toMatchObject({scope:'card_pool_research',printing:'test-1',variant:'normal',include_deck:false})
 fireEvent.click(ask)
 expect(screen.getByText('About this exact card.')).toBeVisible()
})

test('collection label leaves the exact printing and finish mutation intact',async()=>{
 const fetch=setup()
 fireEvent.click(await screen.findByRole('button',{name:'Add one test-1 normal'}))
 await waitFor(()=>expect(screen.getByLabelText('Exact variation owned')).toHaveTextContent('3'))
 const write=fetch.mock.calls.find(([,init])=>init?.method==='PUT')!
 expect(write[0]).toBe('/api/v1/collection/test-1')
 expect(JSON.parse(write[1]!.body as string)).toEqual({variant:'normal',delta:1})
})
