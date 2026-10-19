import {test,expect} from './fixtures'

test('unavailable contexts are visibly distinct in both themes and selecting a card enables its context',async({page,request})=>{
 const card=(await(await request.get('/api/v1/cards?category=Trainer&q=Ultra+Ball')).json()).cards[0]
 const workspace=await(await request.get('/api/v1/deck-workspace')).json()
 await page.route('**/api/v1/deck-workspace',r=>r.fulfill({json:{...workspace,deck:{...workspace.deck,entries:[]}}}))
 await page.goto(`/deck-builder/cards/${card.id}?variant=normal`)
 const selected=page.getByRole('radio',{name:'Selected Card'}),active=page.getByRole('radio',{name:'Active Deck'}),general=page.getByRole('radio',{name:'Ask anything'})
 await expect(selected).toBeDisabled();await expect(active).toBeDisabled()
 for(const theme of ['light','dark']){
  await page.evaluate(theme=>document.documentElement.setAttribute('data-theme',theme),theme)
  for(const radio of [selected,active]){
   const label=radio.locator('..')
   await expect(label).toHaveText(/Unavailable/)
   await expect(label).toHaveCSS('cursor','not-allowed')
   await expect(label).toHaveCSS('border-top-style','dashed')
   expect(await label.evaluate(e=>getComputedStyle(e).color)).not.toBe(await general.locator('..').evaluate(e=>getComputedStyle(e).color))
  }
 }
 await page.getByRole('button',{name:'Ask About This Card'}).click()
 await expect(selected).toBeEnabled();await expect(selected).toBeChecked()
 await expect(selected.locator('..')).not.toHaveText(/Unavailable/)
 await expect(active).toBeDisabled()
 await expect(page.getByRole('textbox',{name:'Ask PokéLab'})).toBeFocused()
})

test('pane resize/collapse/reset/storage and explicit card/deck conversation submission',async({page,request},info)=>{
 const card=(await(await request.get('/api/v1/cards?category=Trainer&q=Ultra+Ball')).json()).cards[0]
 const before=await(await request.get('/api/v1/deck-workspace')).json()
 // This check requires a populated deck; do not depend on a previous QA run.
 await page.route('**/api/v1/deck-workspace',r=>r.fulfill({json:{...before,deck:{...before.deck,entries:[{identity:'fixture-existing',printing_id:card.id,variant:'normal',name:card.name,category:'Trainer',quantity:1,allocations:[],owned:null,presentation_available:true}]},validation:{...before.validation,state:'IN_PROGRESS',total:1,categories:{Trainer:1}}}}))
 const calls:any[]=[]
 await page.route('**/api/v1/agent/status',r=>r.fulfill({json:{available:true,provider:'gemini',model:'fixture'}}))
 await page.route('**/api/v1/agent/research',r=>{calls.push(r.request().postDataJSON());return r.fulfill({json:{status:'answered',conversation_id:'a'.repeat(32),answer:{paragraphs:[{text:`Answer ${calls.length}`,evidence:[]}],facts:[]}}})})
 await page.goto(`/deck-builder/cards/${card.id}?variant=normal`)
 const deck=page.getByRole('complementary',{name:'Active deck'}),agent=page.getByRole('complementary',{name:'PokéLab Agent'})
 await expect(deck).toBeVisible()
 const divider=page.getByRole('separator',{name:'Resize Active Deck and Agent'})
 const initial=(await deck.boundingBox())!.width,box=(await divider.boundingBox())!
 await page.mouse.move(box.x+box.width/2,box.y+200);await page.mouse.down();await page.mouse.move(box.x+100,box.y+200,{steps:8});await page.mouse.up()
 expect((await deck.boundingBox())!.width).toBeGreaterThan(initial+20)
 expect((await agent.boundingBox())!.width).toBeGreaterThanOrEqual(240)
 const saved=await page.evaluate(()=>localStorage.getItem('pokelab.workspace-split.v1'))
 await page.reload();await expect(divider).toHaveAttribute('aria-valuenow',String(Math.round(Number(saved)*100)))
 await divider.dblclick();await expect(divider).toHaveAttribute('aria-valuenow','48')
 await page.getByRole('button',{name:'Collapse Active Deck'}).click();await expect(deck).toBeHidden()
 expect((await agent.boundingBox())!.width).toBeGreaterThan(500)
 await agent.getByRole('button',{name:'Toggle Agent panel'}).click();await expect(page.locator('.workspace-panes')).toHaveClass(/both-collapsed/)
 await page.getByRole('button',{name:'Expand Active Deck'}).click();await expect(deck).toBeVisible()
 await agent.getByRole('button',{name:'Toggle Agent panel'}).click();await expect(divider).toBeVisible()
 await page.getByRole('button',{name:'Ask About This Card'}).click()
 const input=agent.getByRole('textbox',{name:'Ask PokéLab'})
 await expect(input).toBeFocused();await expect(agent.getByRole('radio',{name:'Selected Card'})).toBeChecked()
 await expect(agent.getByLabel('Suggested questions').getByRole('button')).toHaveCount(5)
 await agent.getByRole('button',{name:'What does this card do?'}).click();await expect(agent.getByText('Answer 1')).toBeVisible()
 expect(calls[0]).toMatchObject({scope:'conversation',primary_context:'selected_card',printing:card.id,variant:'normal',include_deck:true,question:'What does this card do?'})
 await agent.getByRole('radio',{name:'Active Deck'}).check()
 await agent.getByRole('button',{name:'What would you change?'}).click();await expect(agent.getByText('Answer 2')).toBeVisible()
 expect(calls[1]).toMatchObject({primary_context:'active_deck',printing:card.id,conversation_id:'a'.repeat(32)})
 await agent.getByRole('radio',{name:'Selected Card'}).check();await input.fill('First line');await input.press('Shift+Enter');await input.pressSequentially('Second line')
 await expect(input).toHaveValue('First line\nSecond line');expect(calls).toHaveLength(2)
 await input.press('Enter');await expect(agent.getByText('Answer 3')).toBeVisible();expect(calls[2].question).toBe('First line\nSecond line')
 await input.fill('   ');await input.press('Enter');await expect(agent.getByRole('button',{name:'Ask',exact:true})).toBeDisabled();expect(calls).toHaveLength(3)
 expect(await(await request.get('/api/v1/deck-workspace')).json()).toEqual(before)
 await page.screenshot({path:info.outputPath('agent-context-and-panes.png')})
})

test('holo opacity grows by half with original cadence and reduced motion',async({page},info)=>{
 await page.goto('/cards/me01-153?variant=holo')
 const surface=page.locator('.detail-art .finish-surface[data-finish="holo"]'),shimmer=surface.locator('.finish-shimmer')
 await expect(shimmer).toHaveCSS('opacity','0.375');await expect(shimmer).toHaveCSS('animation-duration','6s')
 const light=surface.locator('.finish-light')
 expect(await light.evaluate(e=>getComputedStyle(e,'::before').opacity)).toBe('0.42')
 expect(await light.evaluate(e=>getComputedStyle(e,'::after').opacity)).toBe('0.36')
 const rainbow=await light.evaluate(e=>getComputedStyle(e,'::before').backgroundImage)
 expect(rainbow).toContain('rgb(255, 56, 100)');expect(rainbow).toContain('rgb(0, 233, 207)')
 await page.locator('.detail-art').screenshot({path:info.outputPath('rainbow-holo.png')})
 await surface.locator('img').hover();await expect(shimmer).toHaveCSS('opacity','0.15')
 await expect.poll(()=>light.evaluate(e=>getComputedStyle(e,'::before').opacity)).toBe('0.6')
 await page.emulateMedia({reducedMotion:'reduce'});await expect(shimmer).toHaveCSS('display','none');await expect(shimmer).toHaveCSS('animation-name','none')
 await expect.poll(()=>light.evaluate(e=>getComputedStyle(e,'::before').opacity)).toBe('0.42')
})

for(const path of ['/', '/collection'])test(`Agent drag resizing and Ask anything on ${path}`,async({page})=>{
 await page.route('**/api/v1/agent/status',r=>r.fulfill({json:{available:true,provider:'gemini',model:'fixture'}}))
 const calls:any[]=[]
 await page.route('**/api/v1/agent/research',r=>{calls.push(r.request().postDataJSON());return r.fulfill({json:{status:'provider_failure',answer:null}})})
 await page.goto(path)
 const agent=page.getByRole('complementary',{name:'PokéLab Agent'}),divider=page.getByRole('separator',{name:'Resize Agent'})
 await expect(agent.getByRole('radio',{name:'Ask anything'})).toBeChecked()
 const before=(await agent.boundingBox())!.width,box=(await divider.boundingBox())!
 await page.mouse.move(box.x+5,box.y+150);await page.mouse.down();await page.mouse.move(box.x-100,box.y+150,{steps:8});await page.mouse.up()
 expect((await agent.boundingBox())!.width).toBeGreaterThan(before+80)
 const saved=await divider.getAttribute('aria-valuenow')
 await page.reload();await expect(divider).toHaveAttribute('aria-valuenow',saved!)
 await agent.getByRole('button',{name:'Build me a Pikachu deck'}).click()
 await expect.poll(()=>calls.length).toBe(1)
 expect(calls[0]).toMatchObject({primary_context:'general',include_deck:false,question:'Build me a Pikachu deck'})
 expect(calls[0].printing).toBeUndefined()
 await divider.dblclick();await expect(divider).toHaveAttribute('aria-valuenow','340')
})

test('both panes reach the same expanded minimum and deck drag snaps to the same collapsed rail',async({page})=>{
 await page.goto('/deck-builder')
 const divider=page.getByRole('separator',{name:'Resize Active Deck and Agent'})
 const deck=page.locator('.workspace-deck'),agent=page.locator('.workspace-agent')
 async function dragTo(deckWidth:number){const box=(await divider.boundingBox())!,root=(await page.locator('.workspace-panes').boundingBox())!;await page.mouse.move(box.x+5,box.y+200);await page.mouse.down();await page.mouse.move(root.x+deckWidth+5,box.y+200,{steps:8});await page.mouse.up()}
 await dragTo(150);expect((await deck.boundingBox())!.width).toBeCloseTo(240,0)
 const root=(await page.locator('.workspace-panes').boundingBox())!
 await dragTo(root.width-150);expect((await agent.boundingBox())!.width).toBeCloseTo(240,0)
 await dragTo(40);await expect(page.getByRole('button',{name:'Expand Active Deck'})).toBeVisible()
 expect((await deck.boundingBox())!.width).toBe(44)
 await page.getByRole('button',{name:'Toggle Agent panel'}).click();expect((await agent.boundingBox())!.width).toBe(44)
})
