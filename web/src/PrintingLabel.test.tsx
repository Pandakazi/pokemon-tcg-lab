import {render,screen,waitFor} from '@testing-library/react'
import {test,expect,vi} from 'vitest'
import {PrintingLabel,printingLabel} from './PrintingLabel'
import {EvidenceValue} from './ResearchAgent'

test('set name, exact collector number and finish are display-only; no invented denominator',()=>{
 expect(printingLabel({set_name:'Verified Expansion',collector_number:'087'})).toBe('Verified Expansion #087')
 expect(printingLabel({})).toBe('Set unavailable (number unavailable)')
 const fetch=vi.fn();vi.stubGlobal('fetch',fetch)
 render(<a href="/deck-builder/cards/me05-087?variant=holo"><PrintingLabel printing="me05-087" set_name="Verified Expansion" collector_number="087" variant="holo" quantity={1}/></a>)
 const link=screen.getByRole('link')
 expect(link).toHaveTextContent('Verified Expansion #087')
 expect(link).toHaveTextContent('holo')
 expect(link).toHaveTextContent('\u00d71')
 expect(link).not.toHaveTextContent('me05-087')
 expect(link).toHaveAttribute('href','/deck-builder/cards/me05-087?variant=holo')
 expect(fetch).not.toHaveBeenCalled()
})

test('evidence allocation labels fetch only exact local metadata and keep missing fields explicit',async()=>{
 const fetch=vi.fn(async(_url:string)=>({ok:true,json:async()=>({card:{id:'exact-87',set:{name:'Verified Expansion'},localId:'087'}})}))
 vi.stubGlobal('fetch',fetch)
 render(<EvidenceValue value={{printing_id:'exact-87',variant:'holo',quantity:1}}/>)
 await waitFor(()=>expect(screen.getByText(/Verified Expansion #087/)).toBeVisible())
 expect(fetch.mock.calls[0][0]).toBe('/api/v1/cards/exact-87')
 expect(screen.queryByText('exact-87')).toBeNull()
})
