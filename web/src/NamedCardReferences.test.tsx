import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {useNamedCardReferences} from './useNamedCardReferences'
import {AgentMarkdown} from './AgentMarkdown'
import {ResearchCardText} from './ResearchCardText'

const references=[{name:'Magma Basin',total:2,candidates:[{printing:'basin-1',name:'Magma Basin',set_name:'Test Expansion A',collector_number:'001',trainer_type:'Stadium',standard:true},{printing:'basin-2',name:'Magma Basin',set_name:'Test Expansion B',collector_number:'002',trainer_type:'Stadium',standard:true}]},{name:'Kindler',total:1,candidates:[{printing:'kindler-1',name:'Kindler',trainer_type:'Supporter',standard:true}]}]
test('all named local cards gain shared previews, including verified Stadium/Supporter, Markdown and printing choice',async()=>{
 const fetch=vi.fn(async(url:string)=>({ok:true,json:async()=>url==='/api/v1/card-name-references'?{references}:{card:{id:url.split('/').pop()!.split('?')[0],image_url:'/local/low.webp'}}}))
 vi.stubGlobal('fetch',fetch)
 function Harness(){const text='Pair **Magma Basin** with `Kindler`.';const cards=useNamedCardReferences(text);return <AgentMarkdown text={text} cards={cards} inspect={()=>{}}/>}
 render(<Harness/>)
 const basin=await screen.findByRole('button',{name:'Magma Basin'}),kindler=screen.getByRole('button',{name:'Kindler'})
 expect(fetch).toHaveBeenCalledTimes(1)
 fireEvent.focus(basin)
 expect(screen.queryByRole('img',{name:'Magma Basin card artwork'})).toBeNull()
 expect(screen.getByRole('tooltip')).toHaveTextContent('exact printing unresolved; choose a printing')
 fireEvent.change(screen.getByRole('combobox',{name:'Preview printing for Magma Basin'}),{target:{value:'basin-2'}})
 await waitFor(()=>expect(fetch.mock.calls.some(([url])=>url==='/api/v1/cards/basin-2?include_image=true')).toBe(true))
 fireEvent.keyDown(window,{key:'Escape'});fireEvent.focus(kindler)
 await waitFor(()=>expect(screen.getByRole('img',{name:'Kindler card artwork'})).toBeVisible())
 expect(screen.getByRole('tooltip')).toHaveTextContent('Supporter')
 expect(fetch.mock.calls.every(([url])=>!url.includes('agent/research')&&!url.includes('competitive'))).toBe(true)
})

test('authoritative active-deck reference beats an arbitrary same-name evidence printing',async()=>{
 const fetch=vi.fn(async()=>({ok:true,json:async()=>({card:{id:'basin-2',image_url:'/cited/low.webp'}})})),inspect=vi.fn()
 vi.stubGlobal('fetch',fetch)
 render(<ResearchCardText text="Magma Basin" cards={[{id:'evidence-id',name:'Magma Basin',printing:'cited-printing'},{id:'catalog:Magma Basin',name:'Magma Basin',printing:'basin-2',resolution:'active_deck',candidates:[references[0].candidates[1]],total:1}]} inspect={inspect}/>)
 fireEvent.focus(screen.getByRole('button',{name:'Magma Basin'}))
 await waitFor(()=>expect(screen.getByRole('img')).toHaveAttribute('src','/cited/high.webp'))
 fireEvent.click(screen.getByRole('button'));expect(inspect).not.toHaveBeenCalled()
 expect(screen.queryByRole('combobox')).toBeNull()
})

test('unavailable name catalog leaves existing content intact',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>({ok:false})))
 function Harness(){const cards=useNamedCardReferences('Magma Basin');return <ResearchCardText text="Magma Basin" cards={cards} inspect={()=>{}}/>}
 render(<Harness/>);await waitFor(()=>expect(screen.getByText('Magma Basin')).toBeVisible());expect(screen.queryByRole('button')).toBeNull()
})


test('ordinary will stays plain and keeps its display capitalization even when Will is a known card',()=>{
 const {container}=render(<ResearchCardText text="meaning you will rely; you Will rely. Play Will." cards={[{id:'will',name:'Will',printing:'will-1'}]} inspect={()=>{}}/>)
 expect(screen.getAllByRole('button',{name:'Will'})).toHaveLength(1)
 expect(container).toHaveTextContent('meaning you will rely; you Will rely. Play Will.')
})

test('lowercase prose names keep their original capitalization',()=>{
 render(<ResearchCardText text="moltres is a backup." cards={[{id:'m',name:'Moltres',printing:'me02-014'}]} inspect={()=>{}}/>)
 expect(screen.getByRole('button',{name:'moltres'})).toBeVisible()
})

test('unresolved legality stays unlinked and mixed exact printings require a choice',()=>{
 render(<ResearchCardText text="Old Suggestion and Moltres" cards={[
  {id:'old',name:'Old Suggestion',printing:'',candidates:[],resolution:'unresolved_legality'},
  {id:'a',name:'Moltres',printing:'me02-014'}, {id:'b',name:'Moltres',printing:'other-1'}]} inspect={()=>{}}/>)
 expect(screen.queryByRole('button',{name:'Old Suggestion'})).toBeNull()
 expect(screen.getByText('Old Suggestion',{exact:false})).toHaveAttribute('title',expect.stringContaining('unresolved'))
 fireEvent.focus(screen.getByRole('button',{name:'Moltres'}))
 expect(screen.getByRole('combobox',{name:'Preview printing for Moltres'})).toHaveValue('')
})


test('a changed authoritative allocation never retains the old preview printing',async()=>{
 const fetch=vi.fn(async(url:string)=>({ok:true,json:async()=>({card:{id:url.split('/').pop()!.split('?')[0],image_url:'/local/low.webp'}})}))
 vi.stubGlobal('fetch',fetch)
 const card=(printing:string)=>({id:'catalog:Moltres',name:'Moltres',printing,candidates:[{printing,name:'Moltres',standard:true,set_name:printing,collector_number:'014'}],total:1,resolution:'active_deck'})
 const {rerender}=render(<ResearchCardText text="Moltres" cards={[card('me02-014')]} inspect={()=>{}}/>)
 fireEvent.focus(screen.getByRole('button',{name:'Moltres'}))
 await waitFor(()=>expect(fetch.mock.calls.some(([url])=>url.includes('me02-014'))).toBe(true))
 rerender(<ResearchCardText text="Moltres" cards={[card('changed-1')]} inspect={()=>{}}/>)
 fireEvent.focus(screen.getByRole('button',{name:'Moltres'}))
 await waitFor(()=>expect(fetch.mock.calls.some(([url])=>url.includes('changed-1'))).toBe(true))
 expect(screen.getByRole('tooltip')).toHaveTextContent('changed-1 #014')
})
