import {MemoryRouter,useLocation} from 'react-router'
import {render,screen,fireEvent,waitFor,within} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {DeckProvider,DeckTray,type Workspace} from './DeckBuilder'

function setup(unavailable=false){
 const workspace:Workspace={schema_version:2,defaults:{},revision:7,deck:{id:'draft',name:'Mixed deck',format:'standard',has_saved:false,dirty:true,entries:[{identity:'same-card',name:'Mixed Basic',category:'Pokemon',quantity:3,printing_id:'first-1',variant:'normal',presentation_available:true,owned:null,allocations:[
  {printing_id:'first-1',variant:'normal',quantity:1,available:true,owned:null,set_name:'First Set',collector_number:'001'},
  {printing_id:'second-2',variant:'reverse',quantity:2,available:!unavailable,owned:null,set_name:'Second Set',collector_number:'002'}]}]},validation:{state:'IN PROGRESS',total:3,categories:{Pokemon:3},reasons:[],unknown:[],limitations:[]},saved:[]}
 const fetch=vi.fn(async(url:string,options?:RequestInit)=>{
  if(url==='/api/v1/deck-workspace')return {ok:true,json:async()=>structuredClone(workspace)}
  const id=url.includes('second-2')?'second-2':'first-1'
  return {ok:true,json:async()=>({card:{id,name:'Mixed Basic',category:'Pokemon',localId:id==='second-2'?'002':'001',set:{id:'set',name:id==='second-2'?'Second Set':'First Set'},image_url:`/${id}/high.webp`}})}
 })
 vi.stubGlobal('fetch',fetch)
 function Location(){const location=useLocation();return <output aria-label="Current route">{location.pathname+location.search}</output>}
 render(<MemoryRouter initialEntries={['/deck-builder']}><DeckProvider><DeckTray/><Location/></DeckProvider></MemoryRouter>)
 return fetch
}

test('list name hover uses the row printing and preserves actions, quantities and navigation',async()=>{
 const fetch=setup(),link=await screen.findByRole('link',{name:'Mixed Basic'})
 expect(fetch).toHaveBeenCalledTimes(1)
 fireEvent.pointerEnter(link)
 const preview=await screen.findByRole('tooltip',{name:'Mixed Basic card preview'})
 expect(await within(preview).findByRole('img')).toHaveAttribute('src','/first-1/high.webp')
 expect(preview).toHaveTextContent('First Set #001')
 expect(preview.querySelector('strong')).toBeNull()
 expect(preview.lastElementChild?.tagName).toBe('SMALL')
 expect(preview.lastElementChild).toHaveTextContent('First Set #001')
 expect(preview).toHaveTextContent('normal')
 expect(preview.parentElement).toBe(document.body)
 expect(link).toHaveAttribute('aria-describedby',preview.id)
 expect(screen.getByRole('button',{name:'Increase Mixed Basic in tray'})).toBeEnabled()
 expect(screen.getByRole('button',{name:'Decrease Mixed Basic in tray'})).toBeEnabled()
 expect(screen.getByRole('button',{name:'Remove all Mixed Basic'})).toBeEnabled()
 expect(within(screen.getByLabelText('Active deck')).getByText('3',{selector:'output'})).toBeVisible()
 fireEvent.keyDown(window,{key:'Escape'})
 expect(screen.queryByRole('tooltip')).toBeNull()
 fireEvent.click(link)
 expect(screen.getByLabelText('Current route')).toHaveTextContent('/deck-builder/cards/first-1?variant=normal')
 expect(fetch.mock.calls.every(([,options])=>!options?.method)).toBe(true)
})

test('each mixed allocation previews its exact printing and finish on keyboard focus',async()=>{
 const fetch=setup(),link=await screen.findByRole('link',{name:/Second Set #002/})
 fireEvent.focus(link)
 const preview=screen.getByRole('tooltip')
 expect(await within(preview).findByRole('img')).toHaveAttribute('src','/second-2/high.webp')
 expect(preview.querySelector('[data-finish="reverse"]')).not.toBeNull()
 expect(preview).toHaveTextContent('Second Set #002')
 expect(link).toHaveAttribute('href','/deck-builder/cards/second-2?variant=reverse')
 expect(fetch.mock.calls.some(([url])=>url==='/api/v1/cards/second-2?include_image=true&variant=reverse')).toBe(true)
 expect(fetch.mock.calls.every(([url])=>!url.includes('competitive')&&!url.includes('agent'))).toBe(true)
 fireEvent.blur(link)
 await waitFor(()=>expect(screen.queryByRole('tooltip')).toBeNull())
})

test('unavailable allocation keeps its own link and does not substitute another printing',async()=>{
 const fetch=setup(true),link=await screen.findByRole('link',{name:/Second Set #002/})
 fireEvent.focus(link)
 expect(screen.getByRole('tooltip')).toHaveTextContent('Presentation unavailable')
 expect(screen.queryByRole('img')).toBeNull()
 expect(link).toHaveAttribute('href','/deck-builder/cards/second-2?variant=reverse')
 expect(fetch.mock.calls.some(([url])=>url.includes('include_image'))).toBe(false)
})
