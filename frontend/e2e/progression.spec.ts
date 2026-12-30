import { expect, test, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

type Entity = {name:string;level:number;stats:number[]}
type Recipe = {result:string;ingredients:string[]}
type Plan = {operations:number;steps:Recipe[]}
const button = (page:Page,name:string) => page.getByRole('button',{name,exact:true})
const policy = (page:Page) => page.getByRole('combobox',{name:'Recipe policy'})
const inspector = (page:Page) => page.getByRole('complementary',{name:'Route details'})
const tree = (page:Page) => page.locator('.vc-tree')
const nodes = (page:Page) => tree(page).locator('.react-flow__node')
const recipe = (page:Page,a:string,b:string) => inspector(page).getByRole('button',{name:new RegExp(a+'.*'+b+'|'+b+'.*'+a)})
const recipesHeading = (page:Page) => inspector(page).getByRole('heading',{name:/^Recipes \(/})
const planHeading = (page:Page) => inspector(page).getByRole('heading',{name:'Recommended route'})
const optimizeEndpoint = '/api/games/p5r/optimize'

test.beforeEach(async ({context,baseURL}) => {
  await context.route(/^https?:\/\//, route =>
    new URL(route.request().url()).origin === new URL(baseURL!).origin ? route.continue() : route.abort())
})

async function open(page:Page,target:string,motion:'reduce'|'no-preference'='reduce') {
  await page.emulateMedia({reducedMotion:motion})
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/tree/'+encodeURIComponent(target))
  await expect(policy(page)).toHaveValue('progression')
  await expect(recipesHeading(page)).toBeVisible()
  await expect(button(page,'Optimize route')).toBeEnabled()
}

async function makeAvailable(page:Page,name:string) {
  await page.getByRole('button',{name:/^Available \(\d+\)$/}).click()
  const modal=page.getByRole('dialog',{name:'Available ingredients'})
  await modal.getByRole('searchbox',{name:'Find ingredients'}).fill(name)
  await modal.getByRole('checkbox',{name:new RegExp('^'+name+'(?:\\s|$)')}).check()
  await modal.getByRole('button',{name:/^Use selection \(\d+\)$/}).click()
  await expect(modal).not.toBeVisible()
}

async function clearAvailable(page:Page) {
  await page.getByRole('button',{name:/^Available \(\d+\)$/}).click()
  const modal=page.getByRole('dialog',{name:'Available ingredients'})
  await modal.getByRole('button',{name:'Clear',exact:true}).click()
  await modal.getByRole('button',{name:'Use selection (0)',exact:true}).click()
  await expect(modal).not.toBeVisible()
}

async function assertDescending(page:Page) {
  // IDs encode branch paths. Repeated ingredient names in unrelated siblings
  // are allowed; every independently visible unowned input must be lower than
  // its immediate parent, and every owned input must stop at that leaf.
  const violations=await page.evaluate(() => {
    const rows=Array.from(document.querySelectorAll('.vc-tree .react-flow__node')).map(row=>{
      const head=row.querySelector('.vc-node-head')!
      return {
        id:row.getAttribute('data-id')!,
        level:Number(head.textContent?.match(/Lv\.\s*(\d+)/)?.[1]),
        owned:head.firstElementChild?.textContent?.trim()==='Owned',
        expandable:!!row.querySelector('button[aria-label^="Expand "],button[aria-label^="Collapse "],button[aria-label^="Show recipes for "]')
      }
    })
    const byId=new Map(rows.map(row=>[row.id,row]))
    return rows.filter(row=>{
      if(row.id==='r') return !Number.isFinite(row.level)
      const parent=byId.get(row.id.slice(0,row.id.lastIndexOf('.')))
      return !parent || !Number.isFinite(row.level) ||
        (row.owned ? row.expandable || rows.some(other=>other.id.startsWith(row.id+'.')) : !(row.level<parent.level))
    })
  })
  expect(violations).toEqual([])
  await expect(tree(page).locator('.vc-node.loop')).toHaveCount(0)
}

test('Alilat blocks its missing Lv84 input, ranks a lower base-level pair and preserves global fusion',async ({page},info)=>{
  await open(page,'Alilat')
  const high=recipe(page,'Ariadne Picaro','Ardha')
  await expect(high).toBeDisabled()
  await expect(high).toContainText('Missing Ardha (Lv. 84) is not lower than Alilat (Lv. 81).')
  await expect(high).not.toHaveAttribute('aria-pressed','true')
  await expect(button(page,'Open Ardha')).toHaveCount(0)
  await expect(nodes(page)).toHaveCount(3)
  await assertDescending(page)

  // Rank against the actual edition's recipes and levels rather than guessing
  // the one winning pair. Compare maximum and total missing base levels, then five-stat sum and count.
  const {entities}:{entities:Entity[]}=await (await page.request.get('/api/games/p5r/catalog')).json()
  const levels=new Map(entities.map(e=>[e.name,e.level]))
  const stats=new Map(entities.map(e=>[e.name,e.stats.reduce((total,value)=>total+value,0)]))
  const raw:Recipe[]=await (await page.request.get('/api/games/p5r/recipes?target=Alilat')).json()
  const rank=(names:string[])=>{
    const values=names.map(n=>levels.get(n)!)
    return [Math.max(0,...values),values.reduce((sum,n)=>sum+n,0),names.reduce((sum,n)=>sum+stats.get(n)!,0),values.length]
  }
  const eligible=raw.filter(r=>r.ingredients.every(n=>levels.get(n)!<81))
  const scored=eligible.map(r=>rank(r.ingredients)).sort((a,b)=>a[0]-b[0]||a[1]-b[1]||a[2]-b[2]||a[3]-b[3])
  const displayed=await nodes(page).evaluateAll(rows=>rows
    .filter(row=>/^r\.\d+$/.test(row.getAttribute('data-id')||''))
    .map(row=>row.querySelector('.vc-tile-main strong')!.textContent!.trim()))
  expect(rank(displayed)).toEqual(scored[0])
  expect(raw).toContainEqual(expect.objectContaining({result:'Alilat',ingredients:expect.arrayContaining(['Ariadne Picaro','Ardha'])}))
  const fuse=await page.request.post('/api/games/p5r/fuse',{headers:{'X-Velvet':'1'},data:{ingredients:['Ariadne Picaro','Ardha']}})
  expect(fuse.status()).toBe(200)
  expect(await fuse.json()).toMatchObject({result:'Alilat'})
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('alilat-progression-before-owned.png')})
  // Load a genuine narrow-viewport page from the outset; a resize of a
  // panned desktop graph would preserve its deliberately chosen viewport.
  const phone=await page.context().newPage()
  try {
    await phone.emulateMedia({reducedMotion:'reduce'})
    await phone.setViewportSize({width:390,height:844})
    await phone.goto('/#/p5r/tree/Alilat')
    await expect(recipe(phone,'Ariadne Picaro','Ardha')).toBeDisabled()
    await expect(nodes(phone)).toHaveCount(3)
    expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
    await expect.poll(()=>phone.evaluate(()=>{
      const canvas=document.querySelector('.vc-canvas')!.getBoundingClientRect()
      const root=document.querySelector('.react-flow__node[data-id="r"]')!.getBoundingClientRect()
      return root.left>=canvas.left-4&&root.right<=canvas.right+4&&root.top>=canvas.top-4&&root.bottom<=canvas.bottom+4
    })).toBe(true)
    if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('phone-alilat-progression.png'),fullPage:true})
  } finally {await phone.close()}

  await makeAvailable(page,'Ardha')
  await expect(high).toBeEnabled()
  await high.click()
  await expect(high).toHaveAttribute('aria-pressed','true')
  const terminal=tree(page).locator('.vc-node').filter({has:button(page,'Open Ardha')})
  await expect(terminal).toContainText('Available from inventory')
  await expect(terminal).toContainText('Owned')
  await expect(terminal.getByRole('button',{name:/Expand|Collapse|Show recipes/})).toHaveCount(0)
  await assertDescending(page)
  await clearAvailable(page)
  await expect(high).toBeDisabled()
  await expect(button(page,'Open Ardha')).toHaveCount(0)
  await expect(nodes(page)).toHaveCount(3)
  await assertDescending(page)
})

test('equal-level missing input is blocked but an owned equal input is a terminal leaf',async ({page})=>{
  await open(page,'Incubus')
  const equal=recipe(page,'Pixie','Cait Sith')
  await expect(equal).toBeDisabled()
  await expect(equal).toContainText('Missing Cait Sith (Lv. 5) is not lower than Incubus (Lv. 5).')
  await assertDescending(page)
  await makeAvailable(page,'Cait Sith')
  await expect(equal).toBeEnabled()
  await equal.click()
  await expect(equal).toHaveAttribute('aria-pressed','true')
  await assertDescending(page)
  await expect(tree(page).locator('.vc-node').filter({has:button(page,'Open Cait Sith')})).toContainText('Available from inventory')
})

test('progression keeps repeated lower ingredients in separate sibling branches',async ({page})=>{
  await open(page,'Incubus')
  const root=recipe(page,'Agathion','Mandrake')
  await expect(root).toBeEnabled()
  await root.click()
  await button(page,'Expand Agathion').click()
  await expect(recipe(page,'Arsène','Pixie')).toHaveAttribute('aria-pressed','true')
  await button(page,'Expand Mandrake').click()
  await expect(recipe(page,'Arsène',"Jack-o'-Lantern")).toHaveAttribute('aria-pressed','true')
  await expect(button(page,'Open Arsène')).toHaveCount(2)
  await assertDescending(page)
})

test('progression descends through a real depth-five chain without ancestor reentry',async ({page})=>{
  await open(page,'Ardha')
  for(const [name,other] of [
    ['Shiva','Parvati'],['Rangda','Barong'],['Choronzon','Stone of Scone'],
    ['Nekomata','Stone of Scone'],['Jack Frost','Regent']
  ]){
    const input=recipe(page,name,other)
    await expect(input).toBeEnabled()
    await input.click()
    await button(page,'Expand '+name).click()
    await expect(inspector(page).getByRole('heading',{name,exact:true})).toBeVisible()
    await assertDescending(page)
  }
  const blocked=recipe(page,'Cait Sith','Nekomata')
  await expect(blocked).toBeDisabled()
  await expect(blocked).toContainText('Would require Nekomata earlier in this branch.')
  await expect(blocked).toContainText('Missing Nekomata (Lv. 17) is not lower than Jack Frost (Lv. 11).')
  await expect(recipe(page,'Kelpie','Succubus')).toBeEnabled()
  await assertDescending(page)
})

test('no lower ordinary recipe is honest; classic requires deliberate opt-in',async ({page})=>{
  await open(page,'Arsène')
  await expect(recipesHeading(page)).toHaveText('Recipes (0/5 usable)')
  await expect(inspector(page).getByText(/No lower-level recipe for this branch/)).toBeVisible()
  const buttons=inspector(page).locator('.vc-recipes').getByRole('button')
  await expect(buttons).toHaveCount(5)
  for(const entry of await buttons.all())await expect(entry).toBeDisabled()
  await expect(nodes(page)).toHaveCount(1)
  await assertDescending(page)
  await policy(page).selectOption('classic')
  await expect(recipe(page,'Obariyon','Orpheus F')).toBeEnabled()
  await expect(recipe(page,'Obariyon','Orpheus F')).toHaveAttribute('aria-pressed','true')
  await expect(nodes(page)).toHaveCount(3)
  await policy(page).selectOption('progression')
  await expect(recipesHeading(page)).toHaveText('Recipes (0/5 usable)')
  await expect(nodes(page)).toHaveCount(1)
})

test('fixed special recipe with a missing equal input cannot silently switch optimizer policy',async ({page},info)=>{
  await open(page,'Trumpeter')
  await expect(recipesHeading(page)).toHaveText('Recipes (0/1 usable)')
  await expect(inspector(page).getByText(/No lower-level recipe for this branch/)).toBeVisible()
  await expect(nodes(page)).toHaveCount(1)
  const pending=page.waitForResponse(r=>r.url().endsWith(optimizeEndpoint)&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const failure=await pending
  expect(failure.request().postDataJSON().mode).toBe('progression')
  expect(failure.status()).toBe(422)
  expect(await failure.json()).toMatchObject({detail:'No lower-level fusion route is available.'})
  await expect(planHeading(page)).not.toBeVisible()
  await expect(inspector(page).getByText(/No lower-level fusion route is available/)).toBeVisible()
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('trumpeter-progression-blocked.png')})
  await expect(policy(page)).toHaveValue('progression')
  await policy(page).selectOption('classic')
  const classic=page.waitForResponse(r=>r.url().endsWith(optimizeEndpoint)&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const response=await classic
  expect(response.request().postDataJSON().mode).toBe('classic')
  expect(response.status()).toBe(200)
  await expect(planHeading(page)).toBeVisible()
  await expect(button(page,'Open Black Rider')).toBeVisible()
  await policy(page).selectOption('progression')
  await makeAvailable(page,'Black Rider')
  await expect(recipesHeading(page)).toHaveText('Recipes (1)')
  const nowAllowed=inspector(page).locator('.vc-recipes').getByRole('button')
  await expect(nowAllowed).toBeEnabled()
  await nowAllowed.click()
  await assertDescending(page)
})

test('progression optimizer cascades a deep real Satanael route when its equal ingredient is available',async ({page})=>{
  await open(page,'Satanael','no-preference')
  await makeAvailable(page,'Black Rider')
  const pending=page.waitForResponse(r=>r.url().endsWith(optimizeEndpoint)&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const response=await pending
  expect(response.request().postDataJSON()).toMatchObject({mode:'progression',target:'Satanael',owned:['Black Rider']})
  expect(response.status()).toBe(200)
  const plan:Plan=await response.json()
  expect(plan.operations).toBeGreaterThan(3)
  await expect(tree(page)).toHaveAttribute('data-revealing','true')
  await expect(planHeading(page)).toBeVisible()
  await expect(tree(page)).not.toHaveAttribute('data-revealing','true',{timeout:10_000})
  await expect(nodes(page)).toHaveCount(1+plan.steps.reduce((sum,step)=>sum+step.ingredients.length,0))
  await assertDescending(page)
})

test('changing recipe policy discards a late result computed under the old policy',async ({page})=>{
  await open(page,'Maria')
  let release!:()=>void
  const gate=new Promise<void>(resolve=>{release=resolve})
  let signal!:(mode:string)=>void
  const waiting=new Promise<string>(resolve=>{signal=resolve})
  await page.route('**/api/games/p5r/optimize',async route=>{
    const response=await route.fetch()
    signal(route.request().postDataJSON().mode)
    await gate
    await route.fulfill({response})
  })
  try {
    await button(page,'Optimize route').click()
    expect(await waiting).toBe('progression')
    await policy(page).selectOption('classic')
    await expect(recipesHeading(page)).toBeVisible()
    const before=await nodes(page).count()
    release()
    await page.waitForTimeout(1700)
    await expect(policy(page)).toHaveValue('classic')
    await expect(planHeading(page)).not.toBeVisible()
    await expect(nodes(page)).toHaveCount(before)
    await expect(tree(page)).not.toHaveAttribute('data-revealing','true')
  } finally {release()}
})

test('a saved plan reopens its deliberately chosen classic recipe policy',async ({page})=>{
  await open(page,'Alilat')
  await button(page,'Sign in').click()
  const modal=page.getByRole('dialog')
  await modal.getByRole('button',{name:'Create account'}).click()
  const id=randomUUID()
  await modal.getByLabel('Display name').fill('Progression test')
  await modal.getByLabel('Email').fill(id+'@example.com')
  await modal.getByLabel('Password').fill('Test-only-'+id)
  await modal.locator('button.primary').click()
  await expect(button(page,'Profile')).toHaveText('Progression test')
  await policy(page).selectOption('classic')
  await button(page,'Save plan').click()
  await page.getByRole('dialog',{name:'Save fusion plan'}).getByLabel('Plan name').fill('Explicit classic route')
  await page.getByRole('dialog',{name:'Save fusion plan'}).getByRole('button',{name:'Save plan',exact:true}).click()
  await expect(page.locator('.snapshot')).toContainText('Explicit classic route')
  await expect(policy(page)).toHaveValue('classic')
  const records=await (await page.request.get('/api/records')).json()
  expect(records).toContainEqual(expect.objectContaining({
    game:'p5r',entity:'Alilat',kind:'plan',title:'Explicit classic route',payload:{owned:[],mode:'classic'}
  }))
  await page.reload()
  await expect(page.locator('.snapshot')).toContainText('Explicit classic route')
  await expect(policy(page)).toHaveValue('classic')
  await policy(page).selectOption('progression')
  await button(page,'Save plan').click()
  await page.getByRole('dialog',{name:'Save fusion plan'}).getByRole('button',{name:'Update plan',exact:true}).click()
  await expect(page.getByRole('dialog',{name:'Save fusion plan'})).toHaveCount(0)
  const updated=await (await page.request.get('/api/records')).json()
  expect(updated).toHaveLength(1)
  expect(updated[0]).toMatchObject({title:'Explicit classic route',payload:{owned:[],mode:'progression'}})
  await page.reload()
  await expect(page.locator('.snapshot')).toContainText('Explicit classic route')
  await expect(policy(page)).toHaveValue('progression')
})

test('actual five-stat totals resolve a genuine equal-level Genbu recipe tie',async ({page},info)=>{
  await open(page,'Genbu')
  const high=recipe(page,'Pixie','Agathion')
  const low=recipe(page,'Pixie','Mandrake')
  await expect(high).toBeEnabled()
  await expect(low).toBeEnabled()
  const {entities}:{entities:Entity[]}=await (await page.request.get('/api/games/p5r/catalog')).json()
  const index=new Map(entities.map(e=>[e.name,e]))
  const score=(names:string[])=>({
    levels:names.map(n=>index.get(n)!.level).sort((a,b)=>a-b),
    stats:names.reduce((sum,n)=>sum+index.get(n)!.stats.reduce((t,v)=>t+v,0),0)
  })
  expect(score(['Pixie','Agathion'])).toEqual({levels:[2,3],stats:35})
  expect(score(['Pixie','Mandrake'])).toEqual({levels:[2,3],stats:29})
  await expect(high).toContainText('Missing base stat sum: 35')
  await expect(low).toContainText('Missing base stat sum: 29')
  await expect(low).toHaveAttribute('aria-pressed','true')
  await expect(high).not.toHaveAttribute('aria-pressed','true')
  await expect(button(page,'Open Mandrake')).toBeVisible()
  await expect(button(page,'Open Agathion')).toHaveCount(0)
  await assertDescending(page)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('genbu-equal-level-lower-stats.png')})
})
