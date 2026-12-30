import { expect,test,type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { ja } from '../src/i18n/ja'
import { en } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ko } from '../src/i18n/ko'

type Entity={name:string;name_ja:string;level:number;arcana:string;trait:string;source_id:string;name_ja_source_id?:string}
type Catalog={entities:Entity[];skills:{name:string;source_id:string}[];sources:{id:string;status:string;notes:string;conflicts:string}[]}
type Recipe={result:string;ingredients:string[];kind:string}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const nav=(page:Page,name:string)=>page.getByRole('navigation',{name:'Main'}).getByRole('button',{name,exact:true})
const rootNodes=(page:Page)=>page.locator('.vc-tree .react-flow__node')
const inspector=(page:Page)=>page.getByRole('complementary',{name:'Route details'})
const recipe=(page:Page,a:string,b:string)=>inspector(page).getByRole('button',{name:new RegExp(a+'.*'+b+'|'+b+'.*'+a)})
test.beforeEach(async({context,baseURL})=>{
  await context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort())
})

async function chooseGame(page:Page,title:string){
  await page.locator('header.masthead').getByRole('button',{name:'Choose game',exact:true}).click()
  await page.getByRole('dialog',{name:'Choose game'}).getByRole('button',{name:title+' Available',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Persona Index'})).toBeVisible()
}

async function calculateUI(page:Page,edition:string,ingredients:string[],result:string,level?:number){
  const first=page.getByRole('combobox',{name:'Ingredient 1'}),second=page.getByRole('combobox',{name:'Ingredient 2'})
  await first.selectOption(ingredients[0])
  await second.selectOption(ingredients[1])
  if(level!==undefined)await page.getByLabel('Current level of '+ingredients[0]).fill(String(level))
  const pending=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click()
  const response=await pending
  expect(response.status()).toBe(200)
  expect(response.request().postDataJSON().ingredients).toEqual(ingredients)
  expect(await response.json()).toMatchObject({result})
  await expect(page.locator('.outcome')).toContainText(result)
}

test('published P5 and Royal use real separate calculators, treasure boundaries, chart and saturation',async({page})=>{
  await page.goto('/#/p5/compendium/Alice')
  await expect(page.getByRole('article',{name:'Alice details'})).toBeVisible()
  const games=await(await page.request.get('/api/games')).json()
  expect(games.filter((g:{available:boolean})=>g.available).map((g:{id:string})=>g.id).sort()).toEqual(['p1-ps1','p1-psp','p2-ep','p2-is','p3','p3-fes','p3p','p3r','p4','p4g','p5','p5r','p5s'])
  const vanilla:Catalog=await(await page.request.get('/api/games/p5/catalog')).json()
  const royal:Catalog=await(await page.request.get('/api/games/p5r/catalog')).json()
  expect(vanilla.entities).toHaveLength(210)
  expect(vanilla.skills).toHaveLength(358)
  expect(royal.entities).toHaveLength(232)
  expect(royal.skills).toHaveLength(525)
  expect(vanilla.entities.find(e=>e.name==='Alice')?.level).toBe(79)
  expect(royal.entities.find(e=>e.name==='Alice')?.level).toBe(83)
  expect(vanilla.entities.find(e=>e.name==='Vasuki')?.arcana).toBe('Hanged')
  expect(royal.entities.find(e=>e.name==='Vasuki')?.arcana).toBe('Star')
  expect(vanilla.entities.every(e=>!e.trait)).toBe(true)
  expect(vanilla.entities.some(e=>e.name==='Raoul')).toBe(false)
  expect(royal.entities.some(e=>e.name==='Raoul')).toBe(true)
  expect((await page.request.get('/api/games/p5/recipes?target=Raoul')).status()).toBe(404)

  await nav(page,'Fusion').click()
  await expect(page.getByRole('heading',{name:'Fusion calculator'})).toBeVisible()
  await calculateUI(page,'p5',['Jack Frost','Makami'],'Shiisaa')
  await calculateUI(page,'p5',['Sandman','Regent'],'Choronzon',24)
  await calculateUI(page,'p5',['Sandman','Regent'],'Queen Mab',30)
  await chooseGame(page,'Persona 5 Royal')
  await nav(page,'Fusion').click()
  await calculateUI(page,'p5r',['Jack Frost','Makami'],'Shiki-Ouji')

  // Source-backed original facts exercise different rule classes against the
  // actual server, not a local hard-coded response or a renamed Royal catalog.
  const cases: {version:'p5'|'p5r';pair:string[];level?:number;result:string|null;kind?:string}[]=[
    {version:'p5',pair:['Belphegor','Mithras'],result:'Okuninushi',kind:'normal'},
    {version:'p5r',pair:['Belphegor','Mithras'],result:'Barong',kind:'normal'},
    {version:'p5',pair:['Hariti','Kushinada'],result:'Yamata-no-Orochi',kind:'normal'},
    {version:'p5',pair:['Anubis','Kelpie'],result:'Clotho',kind:'normal'},
    {version:'p5r',pair:['Anubis','Kelpie'],result:null},
    {version:'p5',pair:['Anubis','Agathion'],result:null},
    {version:'p5',pair:['Seiryu','Crystal Skull'],level:67,result:null},
    {version:'p5r',pair:['Seiryu','Crystal Skull'],level:67,result:'Dionysus',kind:'treasure'},
    {version:'p5',pair:['Vishnu','Yoshitsune'],result:'Mother Harlot',kind:'normal'},
    {version:'p5',pair:['Belial','Lakshmi'],result:'Bishamonten',kind:'normal'},
    {version:'p5',pair:['Zaou-Gongen','Sandalphon'],result:'Futsunushi',kind:'normal'},
    {version:'p5r',pair:['Zaou-Gongen','Sandalphon'],result:'Surt',kind:'normal'},
    {version:'p5',pair:['Raoul','Jack Frost'],result:null},
  ]
  for(const item of cases){
    const response=await page.request.post('/api/games/'+item.version+'/fuse',{
      headers:{'X-Velvet':'1'},data:{ingredients:item.pair,...(item.level!==undefined?{level:item.level}:{})}
    })
    expect(response.status(),JSON.stringify(item)).toBe(item.result?200:422)
    if(item.result)expect(await response.json()).toMatchObject({result:item.result,kind:item.kind})
  }
  const allowed=async(version:string,target:string)=>{
    const response=await page.request.get('/api/games/'+version+'/allowed-skills?target='+encodeURIComponent(target))
    expect(response.status()).toBe(200)
    return await response.json() as string[]
  }
  // Verified original ordinary inheritance differs from Royal. Natural
  // donors retain their native skills; skill-card routes are not modeled.
  expect(await allowed('p5','Arsène')).toContain('Black Viper')
  expect(await allowed('p5','Satanael')).toContain('Black Viper')
  expect(await allowed('p5r','Arsène')).not.toContain('Black Viper')
  for(const donor of ['Yamata-no-Orochi','Asura-Ou','Mada','Satanael'])
    expect(await allowed('p5',donor)).toContain('Unshaken Will')
  expect(await allowed('p5','Arsène')).not.toContain('Unshaken Will')
  expect(await allowed('p5','Pixie')).not.toContain('Unshaken Will')
  async function skillUI(version:string,target:string,name:string,present:boolean,nativeSkill=false){
    await page.goto('/#/'+version+'/build/'+encodeURIComponent(target))
    await expect(page.getByText(en['build.inheritanceScope'],{exact:true})).toBeVisible()
    await page.getByRole('searchbox',{name:'Search skills'}).fill(name)
    await expect(page.locator('.skill-list')).toBeVisible()
    const option=page.locator('.skill-list .choose-skill').filter({hasText:name})
    if(present){
      await expect(option).toBeVisible()
      await expect(option).toContainText(nativeSkill?en['build.native']:en['build.inherited'])
    }else{
      await expect(option).toHaveCount(0)
      await expect(page.getByText(en['build.noMatchingSkills'],{exact:true})).toBeVisible()
    }
  }
  await skillUI('p5','Arsène','Black Viper',true)
  await skillUI('p5r','Arsène','Black Viper',false)
  await skillUI('p5','Mada','Unshaken Will',true,true)
  await skillUI('p5','Pixie','Unshaken Will',false)
})

test('original P5 progression and ancestor cycles use original data and never silently relax policy',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.goto('/#/p5/tree/Trumpeter')
  const policy=page.getByRole('combobox',{name:'Recipe policy'})
  await expect(policy).toHaveValue('progression')
  await expect(inspector(page).getByRole('heading',{name:'Recipes (0/1 usable)',exact:true})).toBeVisible()
  await expect(inspector(page).getByText(/No lower-level recipe for this branch/)).toBeVisible()
  const denied=page.waitForResponse(r=>r.url().endsWith('/api/games/p5/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  expect((await denied).status()).toBe(422)
  await expect(policy).toHaveValue('progression')
  await button(page,'Available (0)').click()
  const inventory=page.getByRole('dialog',{name:'Available ingredients'})
  await inventory.getByRole('searchbox',{name:'Find ingredients'}).fill('Black Rider')
  await inventory.getByRole('checkbox',{name:/^Black Rider/}).check()
  await inventory.getByRole('button',{name:'Use selection (1)',exact:true}).click()
  await expect(inspector(page).getByRole('heading',{name:'Recipes (1)',exact:true})).toBeVisible()
  const accepted=page.waitForResponse(r=>r.url().endsWith('/api/games/p5/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const response=await accepted
  expect(response.status()).toBe(200)
  expect(response.request().postDataJSON()).toMatchObject({target:'Trumpeter',mode:'progression',owned:['Black Rider']})
  const plan:{operations:number;steps:Recipe[]}=await response.json()
  expect(plan.operations).toBeGreaterThan(0)
  await expect(inspector(page).getByRole('heading',{name:'Recommended route'})).toBeVisible()
  await expect(rootNodes(page)).toHaveCount(1+plan.steps.reduce((n,r)=>n+r.ingredients.length,0))
  const violation=await rootNodes(page).evaluateAll(rows=>{
    const nodes=rows.map(node=>{
      const head=node.querySelector('.vc-node-head')!
      return{id:node.getAttribute('data-id')!,level:Number(head.textContent?.match(/Lv\.\s*(\d+)/)?.[1]),owned:head.firstElementChild?.textContent?.trim()==='Owned',
        expandable:!!node.querySelector('button[aria-label^="Expand "], button[aria-label^="Collapse "], button[aria-label^="Show recipes for "]')}
    })
    const byId=new Map(nodes.map(n=>[n.id,n]))
    return nodes.filter(n=>n.id!=='r'&&(n.owned?(n.expandable||nodes.some(x=>x.id.startsWith(n.id+'.'))):!(n.level<byId.get(n.id.slice(0,n.id.lastIndexOf('.')))!.level)))
  })
  expect(violation).toEqual([])
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)

  // A separate original-game tree has six ancestor-blocked recipes for
  // Arsène, while Royal has five. The classic mode may never show a loop.
  await page.getByLabel('Target Persona').selectOption('Obariyon')
  await policy.selectOption('classic')
  const first=recipe(page,"Jack-o'-Lantern",'Kelpie')
  await expect(first).toBeEnabled()
  await first.click()
  await button(page,'Expand Kelpie').click()
  await button(page,'Expand Arsène').click()
  await expect(inspector(page).getByRole('heading',{name:'Recipes (0/6 usable)',exact:true})).toBeVisible()
  const blocked=inspector(page).locator('.vc-recipes').getByRole('button')
  await expect(blocked).toHaveCount(6)
  for(const item of await blocked.all()){
    await expect(item).toBeDisabled()
    await expect(item).toContainText('Would require Obariyon earlier in this branch.')
  }
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await expect(rootNodes(page)).toHaveCount(5)
})

test('real edition marks, named builds/plans and profile locale stay independent',async({page})=>{
  test.setTimeout(120_000)
  await page.goto('/#/p5r/compendium/Alice')
  await button(page,'Sign in').click()
  let modal=page.getByRole('dialog')
  await modal.getByRole('button',{name:'Create account',exact:true}).click()
  const id=randomUUID()
  await modal.getByLabel('Display name').fill('Dual edition test')
  await modal.getByLabel('Email').fill(id+'@example.com')
  await modal.getByLabel('Password').fill('Test-only-'+id)
  async function register(){
    const pending=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST')
    await modal.locator('button.primary').click()
    return pending
  }
  let response=await register()
  if(response.status()===429){
    const wait=Number(response.headers()['retry-after'])
    expect(wait).toBeGreaterThan(0)
    expect(wait).toBeLessThanOrEqual(60)
    await page.waitForTimeout((wait+1)*1000)
    response=await register()
  }
  expect(response.status()).toBe(201)
  await expect(button(page,'Profile')).toHaveText('Dual edition test')
  const profile=await(await page.request.get('/api/me')).json()
  const headers={'X-Velvet':'1','X-Velvet-Expected-User':String(profile.id)}
  const gamePreference=await page.request.patch('/api/me',{headers,data:{preferences:{game:'p5'}}})
  expect(gamePreference.status()).toBe(200)
  expect((await gamePreference.json()).preferences.game).toBe('p5')
  await page.reload()
  for(const [edition,title,level] of [['p5r','Persona 5 Royal',83],['p5','Persona 5',79]] as const){
    if(edition==='p5')await chooseGame(page,title)
    await page.getByRole('searchbox',{name:'Search Personas'}).fill('Alice')
    await button(page,'View Alice').click()
    await expect(page.locator('.poster .level')).toHaveText('Lv. '+level)
    const mark=button(page,'Owned Alice')
    await expect(mark).toHaveAttribute('aria-pressed','false')
    await mark.click()
    await expect(mark).toHaveAttribute('aria-pressed','true')
    await nav(page,'Build Planner').click()
    await expect(page.getByText(en['build.inheritanceScope'],{exact:true})).toBeVisible()
    await page.getByLabel('Build name').fill('Shared title')
    await button(page,'Save build').click()
    await expect(button(page,'Update build')).toBeVisible()
    await nav(page,'Fusion Tree').click()
    await button(page,'Save plan').click()
    modal=page.getByRole('dialog',{name:'Save fusion plan'})
    await modal.getByLabel('Plan name').fill('Shared title')
    await modal.getByRole('button',{name:'Save plan',exact:true}).click()
    await expect(page.locator('.snapshot')).toContainText('Shared title')
  }
  const records=await(await page.request.get('/api/records')).json()
  expect(records).toHaveLength(6)
  for(const edition of ['p5','p5r']){
    expect(records.filter((r:{game:string})=>r.game===edition)).toEqual(expect.arrayContaining([
      expect.objectContaining({game:edition,kind:'owned',entity:'Alice'}),
      expect.objectContaining({game:edition,kind:'build',entity:'Alice',title:'Shared title'}),
      expect.objectContaining({game:edition,kind:'plan',entity:'Alice',title:'Shared title'})
    ]))
  }
  expect(new Set(records.map((r:{id:string})=>r.id)).size).toBe(6)

  // Explicit account locale persists across both edition routes and does not
  // reset the separate game preference (profile form does not edit that field).
  await button(page,'Profile').click()
  modal=page.getByRole('dialog',{name:'Profile'})
  await modal.getByRole('combobox',{name:'Language'}).selectOption('ja')
  await modal.getByRole('button',{name:'Save preferences',exact:true}).click()
  await expect(page.locator('html')).toHaveAttribute('lang','ja')
  const updated=await(await page.request.get('/api/me')).json()
  expect(updated.preferences).toMatchObject({game:'p5',locale:'ja'})
  await page.goto('/#/p5r/compendium/Alice')
  await expect(page.locator('html')).toHaveAttribute('lang','ja')
  await expect(page.locator('.poster .level')).toContainText('83')
  await page.goto('/#/p5/compendium/Alice')
  await expect(page.locator('html')).toHaveAttribute('lang','ja')
  await expect(page.locator('.poster .level')).toContainText('79')
  await expect(page.locator('.dossier h1')).toHaveText('アリス')
  expect(await(await page.request.get('/api/records')).json()).toEqual(records)
})

test('published original P5 shows its own contextual sources and localized status',async({page},info)=>{
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5/compendium/Black%20Rider')
  const catalog:Catalog=await(await page.request.get('/api/games/p5/catalog')).json()
  const rider=catalog.entities.find(e=>e.name==='Black Rider')!
  const source=catalog.sources.find(s=>s.id===rider.source_id)!
  expect(source.status).toBe('Conflicting')
  await expect(page.getByText(en['source.coverageNotice'],{exact:true})).toBeVisible()
  await button(page,'Language').click()
  await page.getByRole('dialog',{name:'Choose language'}).getByRole('button',{name:/^日本語(?:\s+JA)?$/}).click()
  await expect(page.locator('html')).toHaveAttribute('lang','ja')
  await expect(page.locator('.dossier h1')).toHaveText(rider.name_ja)
  await expect(page.locator('.dossier .japanese')).toHaveText('Black Rider')
  await button(page,ja['source.recordSources']+' · '+ja['source.Conflicting']).click()
  const modal=page.getByRole('dialog',{name:ja['catalog.dataSources']})
  await expect(modal.getByText(ja['source.coverageDetail'],{exact:true})).toBeVisible()
  const cards=modal.locator('.source')
  await expect(cards).toHaveCount(catalog.sources.length)
  const relevant=catalog.sources.filter(s=>s.id===rider.source_id||s.id===rider.name_ja_source_id).map(s=>s.id)
  for(const [i,id] of relevant.entries())await expect(cards.nth(i).getByRole('link',{name:id,exact:true})).toBeVisible()
  const primary=cards.filter({has:page.getByRole('link',{name:rider.source_id,exact:true})})
  await expect(primary).toContainText(ja['source.Conflicting'])
  await expect(primary.getByText(source.notes,{exact:true})).toBeVisible()
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('p5-black-rider-ja-sources.png')})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
  await expect.poll(()=>modal.evaluate(el=>{
    const r=el.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.top>=-1&&r.bottom<=innerHeight+1
  })).toBe(true)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('p5-black-rider-ja-mobile-sources.png')})
})

test('actual original P5 stays canonical under all four interface languages',async({page},info)=>{
  test.setTimeout(60_000)
  const messages={en,ru,ja,ko}
  const names={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
  await page.goto('/#/p5/compendium/Alice')
  let current:'en'|'ru'|'ja'|'ko'='en'
  const catalog:Catalog=await(await page.request.get('/api/games/p5/catalog')).json()
  const alice=catalog.entities.find(e=>e.name==='Alice')!
  for(const locale of ['en','ru','ja','ko'] as const){
    const m=messages[locale]
    if(locale!==current){
      await page.locator('header.masthead').getByRole('button',{name:messages[current]['common.language'],exact:true}).click()
      await page.getByRole('dialog',{name:messages[current]['common.languageChoose']})
        .getByRole('button',{name:new RegExp('^'+names[locale]+'(?:\\s+'+locale.toUpperCase()+')?$')}).click()
    }
    await expect(page.locator('html')).toHaveAttribute('lang',locale)
    await expect(page.locator('.app')).toHaveAttribute('data-game','p5')
    await expect(page.locator('.dossier h1')).toHaveText(locale==='ja'?alice.name_ja:'Alice')
    await expect(page.locator('.poster .level')).toContainText('79')
    await expect(page.locator('.trait-strip').getByText(m['catalog.trait'],{exact:true})).toHaveCount(0)
    await expect(page.getByText(m['source.coverageNotice'],{exact:true})).toBeVisible()
    const main=page.getByRole('navigation',{name:m['nav.main']})
    await main.getByRole('button',{name:m['nav.fusion'],exact:true}).click()
    await expect(page.getByRole('heading',{name:m['fusion.calculator']})).toBeVisible()
    await expect(page.getByRole('combobox',{name:m['fusion.recipeTarget']})).toHaveValue('Alice')
    await page.locator('.recipe-list button').first().click()
    const pending=page.waitForResponse(r=>r.url().endsWith('/api/games/p5/fuse')&&r.request().method()==='POST')
    await page.getByRole('button',{name:m['fusion.calculate'],exact:true}).click()
    const response=await pending
    expect(response.status()).toBe(200)
    expect(response.request().postDataJSON().ingredients.sort()).toEqual(['Belial','Nebiros'])
    expect(await response.json()).toMatchObject({result:'Alice'})
    await expect(page.locator('.outcome')).toContainText(locale==='ja'?alice.name_ja:'Alice')
    await main.getByRole('button',{name:m['nav.build'],exact:true}).click()
    await expect(page.getByText(m['build.inheritanceScope'],{exact:true})).toBeVisible()
    await page.goto('/#/p5/compendium/Alice')
    await expect(page.locator('html')).toHaveAttribute('lang',locale)
    await expect(page.locator('.dossier h1')).toBeVisible()
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-actual-p5-catalog.png')})
    current=locale
  }
  expect((await page.request.get('/api/games/smt3/catalog')).status()).toBe(404)
})


