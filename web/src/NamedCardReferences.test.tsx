import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {useNamedCardReferences} from './useNamedCardReferences'
import {AgentMarkdown} from './AgentMarkdown'
import {ResearchCardText} from './ResearchCardText'

const references=[{name:'Magma Basin',total:2,candidates:[{printing:'basin-1',name:'Magma Basin',trainer_type:'Stadium',standard:false},{printing:'basin-2',name:'Magma Basin',trainer_type:'Stadium',standard:false}]},{name:'Kindler',total:1,candidates:[{printing:'kindler-1',name:'Kindler',trainer_type:'Supporter',standard:false}]}]
test('all named local cards gain shared previews, including rotated Stadium/Supporter, Markdown and printing choice',async()=>{
 const fetch=vi.fn(async(url:string)=>({ok:true,json:async()=>url==='/api/v1/card-name-references'?{references}:{card:{id:url.split('/').pop()!.split('?')[0],image_url:'/local/low.webp'}}}))
 vi.stubGlobal('fetch',fetch)
 function Harness(){const text='Pair **Magma Basin** with `Kindler`.';const cards=useNamedCardReferences(text);return <AgentMarkdown text={text} cards={cards} inspect={()=>{}}/>}
 render(<Harness/>)
 const basin=await screen.findByRole('button',{name:'Magma Basin'}),kindler=screen.getByRole('button',{name:'Kindler'})
 expect(fetch).toHaveBeenCalledTimes(1)
 fireEvent.focus(basin)
 await waitFor(()=>expect(screen.getByRole('img',{name:'Magma Basin card artwork'})).toHaveAttribute('src','/local/high.webp'))
 expect(screen.getByRole('tooltip')).toHaveTextContent('Local card reference · preview printing basin-1')
 expect(screen.getByRole('tooltip')).toHaveTextContent('Not marked Standard legal')
 fireEvent.change(screen.getByRole('combobox',{name:'Preview printing for Magma Basin'}),{target:{value:'basin-2'}})
 await waitFor(()=>expect(fetch.mock.calls.some(([url])=>url==='/api/v1/cards/basin-2?include_image=true')).toBe(true))
 fireEvent.keyDown(window,{key:'Escape'});fireEvent.focus(kindler)
 await waitFor(()=>expect(screen.getByRole('img',{name:'Kindler card artwork'})).toBeVisible())
 expect(screen.getByRole('tooltip')).toHaveTextContent('Supporter')
 expect(fetch.mock.calls.every(([url])=>!url.includes('agent/research')&&!url.includes('competitive'))).toBe(true)
})

test('an evidence printing retains priority over a catalog match',async()=>{
 const fetch=vi.fn(async()=>({ok:true,json:async()=>({card:{id:'cited-printing',image_url:'/cited/low.webp'}})})),inspect=vi.fn()
 vi.stubGlobal('fetch',fetch)
 render(<ResearchCardText text="Magma Basin" cards={[{id:'evidence-id',name:'Magma Basin',printing:'cited-printing'},{id:'catalog:Magma Basin',name:'Magma Basin',printing:'basin-1',candidates:references[0].candidates}]} inspect={inspect}/>)
 fireEvent.focus(screen.getByRole('button',{name:'Magma Basin'}))
 await waitFor(()=>expect(screen.getByRole('img')).toHaveAttribute('src','/cited/high.webp'))
 fireEvent.click(screen.getByRole('button'));expect(inspect).toHaveBeenCalledWith('evidence-id')
 expect(screen.queryByRole('combobox')).toBeNull()
})

test('unavailable name catalog leaves existing content intact',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>({ok:false})))
 function Harness(){const cards=useNamedCardReferences('Magma Basin');return <ResearchCardText text="Magma Basin" cards={cards} inspect={()=>{}}/>}
 render(<Harness/>);await waitFor(()=>expect(screen.getByText('Magma Basin')).toBeVisible());expect(screen.queryByRole('button')).toBeNull()
})
