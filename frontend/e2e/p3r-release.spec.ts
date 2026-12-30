import { expect,test,type Page,type BrowserContext } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { en,type MessageKey,type Messages } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ja } from '../src/i18n/ja'
import { ko } from '../src/i18n/ko'

type Entity={name:string;name_ja?:string;level:number;arcana:string;stats:number[];elems:string[];skills:Record<string,number>;trait:string;treasure:boolean;source_id:string}
type Catalog={entities:Entity[];skills:{name:string;element:string;transferable:boolean;source_id:string}[];sources:{id:string;status:string;notes:string}[];metadata?:{
  default_persona:string;affinity_elements:string[];affinity_codes:Record<string,string>;skill_elements:string[];
  features:Record<string,boolean>;source_only:string[];inheritance_scope:string;source_id:string
}}
type Recipe={result:string;ingredients:string[];kind:string}
type Locale='en'|'ru'|'ja'|'ko'
const language:Record<Locale,Messages>={en,ru,ja,ko}
const native={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const elements=['slash','strike','pierce','fire','ice','electric','wind','light','dark','almighty']
const names=['Slash','Strike','Pierce','Fire','Ice','Elec','Wind','Light','Dark','Almighty']
const arcanas=['Fool','Magician','Priestess','Empress','Emperor','Hierophant','Lovers','Chariot','Justice','Hermit','Fortune','Strength','Hanged','Death','Temperance','Devil','Tower','Star','Moon','Sun','Judgement','Aeon']
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const nav=(page:Page,name:string)=>page.getByRole('navigation',{name:'Main'}).getByRole('button',{name,exact:true})
const grid=(page:Page)=>page.locator('.affinities .match')
const inspector=(page:Page)=>page.getByRole('complementary',{name:'Route details'})
const tree=(page:Page)=>page.locator('.vc-tree')
const nodes=(page:Page)=>tree(page).locator('.react-flow__node')
const recipe=(page:Page,a:string,b:string)=>inspector(page).getByRole('button',{name:new RegExp(a+'.*'+b+'|'+b+'.*'+a)})
const policy=(page:Page)=>page.getByRole('combobox',{name:'Recipe policy'})
const originOnly=async(context:BrowserContext,baseURL:string)=>context.route(/^https?:\/\//,route=>
  new URL(route.request().url()).origin===new URL(baseURL).origin?route.continue():route.abort())

// Real release integration: all three editions are migrated and seeded by
// the actual release registry. No browser route fabricates data or results.
test.beforeEach(async({context,baseURL})=>originOnly(context,baseURL!))
async function catalog(page:Page,edition:string):Promise<Catalog>{
  const response=await page.request.get('/api/games/'+edition+'/catalog')
  expect(response.status()).toBe(200)
  return response.json()
}
async function assertGrid(page:Page,labels:string[]=names){
  await expect(grid(page).locator('dt')).toHaveText(labels)
  expect(await grid(page).evaluateAll(rows=>rows.map(row=>row.getAttribute('data-element')))).toEqual(elements)
}
async function languageTo(page:Page,from:Locale,to:Locale){
  await page.locator('header.masthead').getByRole('button',{name:language[from]['common.language'],exact:true}).click()
  const modal=page.getByRole('dialog',{name:language[from]['common.languageChoose']})
  await modal.getByRole('button',{name:new RegExp('^'+native[to]+'(?:\\s+'+to.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',to)
}

test('published Reload has its own metadata, precise affinity semantics, ordinary skills and theme',async({page},info)=>{
  await page.goto('/#/p3r/compendium')
  const games=await(await page.request.get('/api/games')).json()
  expect(games.filter((g:{available:boolean})=>g.available).map((g:{id:string})=>g.id).sort()).toEqual(['p1-ps1','p1-psp','p2-ep','p2-is','p3','p3-fes','p3p','p3r','p4','p4g','p5','p5r','p5s'])
  const data=await catalog(page,'p3r')
  expect(data.entities).toHaveLength(194)
  expect(data.skills).toHaveLength(333)
  expect(data.skills.filter(s=>s.transferable)).toHaveLength(306)
  expect(new Set(data.entities.map(e=>e.arcana))).toEqual(new Set(arcanas))
  expect(data.entities.every(e=>!e.trait&&!e.treasure)).toBe(true)
  expect(data.metadata).toMatchObject({
    default_persona:'Orpheus',affinity_elements:elements,
    affinity_codes:{'-':'neutral',wk:'weak',rs:'resist',nu:'null',rp:'repel',ab:'drain'},
    skill_elements:[...elements,'ailment','healing','support','passive'],
    features:{traits:false,treasures:false,skill_cards:false,heart_items:false,theurgy:false},
    source_only:['heart_items','skill_cards','theurgy'],inheritance_scope:'ordinary_native_donor'
  })
  expect(data.sources.some(s=>s.id===data.metadata!.source_id)).toBe(true)
  const orpheus=data.entities.find(e=>e.name==='Orpheus')!
  const frost=data.entities.find(e=>e.name==='Jack Frost')!
  expect(orpheus).toMatchObject({level:1,arcana:'Fool',stats:[2,2,2,3,2],elems:['-','-','-','rs','-','wk','-','-','wk','-']})
  expect(orpheus.skills).toMatchObject({Agi:0,Dia:3,Bash:4})
  expect(frost).toMatchObject({level:8,arcana:'Magician',elems:['-','-','-','wk','nu','-','-','-','-','-']})
  expect(frost.skills).toMatchObject({Bufu:0,Pulinpa:0,Mabufu:10})
  expect(data.skills.some(s=>s.name==='Cadenza'||s.name==='Armageddon')).toBe(false)
  const royal=await catalog(page,'p5r'),original=await catalog(page,'p5')
  expect(royal.metadata).toBeUndefined()
  expect(original.metadata).toBeUndefined()
  expect(royal.entities.find(e=>e.name==='Orpheus')?.level).toBe(26)
  expect(original.entities.find(e=>e.name==='Orpheus')?.level).toBe(26)

  const dossier=page.locator('.dossier'),poster=dossier.locator('.poster')
  await expect(dossier.locator('h1')).toHaveText('Orpheus')
  await expect(poster.locator('.level')).toHaveText('Lv. 1')
  await assertGrid(page)
  for(const [element,response] of [['fire','resist'],['electric','weak'],['dark','weak'],['ice','neutral'],['wind','neutral'],['almighty','neutral']])
    await expect(grid(page).filter({has:page.locator('dt',{hasText:names[elements.indexOf(element)]})})).toHaveAttribute('data-response',response)
  await expect(dossier.getByText('Trait',{exact:true})).toHaveCount(0)
  await expect(dossier.getByText('Inherits',{exact:true})).toHaveCount(0)
  await expect(dossier.locator('.portrait.reload-mark')).toBeVisible()
  expect(await dossier.locator('.portrait.reload-mark').evaluate(e=>getComputedStyle(e).backgroundImage)).not.toMatch(/portraits\.webp|arcana\.webp/)
  await expect(page.locator('.app')).toHaveAttribute('data-game','p3r')
  await expect(poster).toHaveCSS('background-color','rgb(13, 66, 134)')
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('p3r-actual-desktop.png')})
  await expect(page.getByText(en['source.coverageNotice'],{exact:true})).toBeVisible()
  await button(page,en['catalog.dataSources']).click()
  const sources=page.getByRole('dialog',{name:en['catalog.dataSources']})
  await expect(sources.getByText(en['source.coverageDetail'],{exact:true})).toBeVisible()
  const profileSource=data.sources.find(s=>s.id===data.metadata!.source_id)!
  const card=sources.locator('.source').filter({has:page.getByRole('link',{name:profileSource.id,exact:true})})
  await expect(card).toContainText(profileSource.notes)
  await sources.getByRole('button',{name:en['common.closeDialog'],exact:true}).click()

  await page.getByRole('searchbox',{name:'Search Personas'}).fill('Orpheus')
  await button(page,'More filters').click()
  const resistance=page.getByRole('combobox',{name:'Resistance or better'})
  const weakness=page.getByRole('combobox',{name:'Weakness',exact:true})
  expect(await resistance.locator('option').evaluateAll(options=>options.slice(1).map(o=>(o as HTMLOptionElement).value))).toEqual(elements)
  await expect(page.getByRole('combobox',{name:'Collection status or type'}).locator('option[value="treasure"]')).toHaveCount(0)
  await expect(page.getByRole('combobox',{name:'Arcana'}).locator('option[value="Aeon"]')).toHaveText('Aeon')
  await resistance.selectOption('fire')
  await expect(button(page,'View Orpheus')).toBeVisible()
  await resistance.selectOption('ice')
  await expect(button(page,'View Orpheus')).toHaveCount(0)
  await resistance.selectOption('')
  await weakness.selectOption('electric')
  await expect(button(page,'View Orpheus')).toBeVisible()
  await weakness.selectOption('wind')
  await expect(button(page,'View Orpheus')).toHaveCount(0)
  await weakness.selectOption('')
  await page.getByRole('searchbox',{name:'Search Personas'}).fill('Jack Frost')
  await button(page,'View Jack Frost').click()
  await expect(poster.locator('.level')).toHaveText('Lv. 8')
  await assertGrid(page)
  await expect(grid(page).filter({has:page.locator('dt',{hasText:'Ice'})})).toHaveAttribute('data-response','null')
  await expect(grid(page).filter({has:page.locator('dt',{hasText:'Fire'})})).toHaveAttribute('data-response','weak')

  await page.goto('/#/p3r/compendium/Orpheus')
  await expect(dossier.getByRole('button',{name:/^Agi\s+Innate/})).toBeVisible()
  await expect(dossier.getByRole('button',{name:/^Dia\s+Lv\. 3/})).toBeVisible()
  const bashSkill=dossier.getByRole('button',{name:/^Bash\s+Lv\. 4/})
  await expect(bashSkill).toBeVisible()
  await bashSkill.click()
  const bashInfo=page.getByRole('dialog',{name:'Bash'})
  await expect(bashInfo.getByText('Strike',{exact:false})).toBeVisible()
  const bashSource=data.skills.find(s=>s.name==='Bash')!.source_id
  await expect(bashInfo.getByRole('heading',{name:en['source.skillSource']})).toBeVisible()
  await expect(bashInfo.getByRole('link',{name:bashSource,exact:true})).toBeVisible()
  await bashInfo.getByRole('button',{name:en['common.closeDialog'],exact:true}).click()
  await nav(page,'Build Planner').click()
  await expect(page.getByText(en['build.ordinaryInheritanceScope'],{exact:true})).toBeVisible()
  await assertGrid(page)
  const skillSearch=page.getByRole('searchbox',{name:'Search skills'})
  await skillSearch.fill('Bash')
  await page.getByRole('combobox',{name:'Skill type'}).selectOption('strike')
  const bash=page.locator('.skill-list .choose-skill').filter({hasText:'Bash'})
  await expect(bash).toBeVisible()
  await expect(bash).toContainText(en['build.native'])
  await page.getByRole('combobox',{name:'Skill type'}).selectOption('pierce')
  await expect(bash).toHaveCount(0)

  await page.goto('/#/p3r/compendium/Orpheus')
  await button(page,'Preferences').click()
  await page.getByLabel('Velvet Room theme').check()
  await button(page,'Save preferences').click()
  await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet')
  await expect(poster).not.toHaveCSS('background-color','rgb(13, 66, 134)')
})

async function fuse(page:Page,edition:string,ingredients:string[],result:string|null,kind?:string,level?:number){
  const response=await page.request.post('/api/games/'+edition+'/fuse',{
    headers:{'X-Velvet':'1'},data:{ingredients,...(level!==undefined?{level}:{})}
  })
  expect(response.status(),JSON.stringify({edition,ingredients,level})).toBe(result?200:422)
  if(result)expect(await response.json()).toMatchObject({result,...(kind?{kind}:{}),ingredients})
}

test('published Reload calculator has independent normal, same-arcana, DLC and fixed special rules',async({page})=>{
  await page.goto('/#/p3r/fusion/Jack%20Frost')
  await expect(page.getByRole('heading',{name:'Fusion calculator'})).toBeVisible()
  await page.getByRole('combobox',{name:'Ingredient 1'}).selectOption('Apsaras')
  await page.getByRole('combobox',{name:'Ingredient 2'}).selectOption('Silky')
  await expect(page.getByLabel(/Current level of/)).toHaveCount(0)
  const pending=page.waitForResponse(r=>r.url().endsWith('/api/games/p3r/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click()
  const actual=await pending
  expect(actual.status()).toBe(200)
  expect(await actual.json()).toMatchObject({result:'Jack Frost',kind:'normal'})
  expect(actual.request().postDataJSON().ingredients).toEqual(['Apsaras','Silky'])
  await expect(page.locator('.outcome')).toContainText('Jack Frost')
  const reverse=await(await page.request.get('/api/games/p3r/recipes?target=Jack%20Frost')).json()
  expect(reverse).toContainEqual(expect.objectContaining({result:'Jack Frost',ingredients:expect.arrayContaining(['Apsaras','Silky'])}))
  await fuse(page,'p5',['Apsaras','Silky'],null)
  await fuse(page,'p5r',['Apsaras','Silky'],null)
  const fixtures:{ingredients:string[];result:string|null;kind?:string;level?:number}[]=[
    {ingredients:['Apsaras','Silky'],result:'Jack Frost',level:99},
    {ingredients:['Apsaras','Tam Lin'],result:'Jack Frost'},
    {ingredients:['Apsaras','Narcissus'],result:"Jack-o'-Lantern"},
    {ingredients:["Jack-o'-Lantern",'Tam Lin'],result:'Captain Kidd'},
    {ingredients:['Jack Frost',"Jack-o'-Lantern"],result:'Nekomata'},
    {ingredients:['Nekomata','Jack Frost'],result:null},
    {ingredients:['Nekomata',"Jack-o'-Lantern"],result:'Jack Frost'},
    {ingredients:['Nekomata','Futsunushi'],result:'Orobas'},
    {ingredients:['Garuda','Helel'],result:'Saturnus'},
    {ingredients:['Apsaras','Kikuri-Hime'],result:'Sarasvati'},
    {ingredients:['Saturnus','Odin'],result:'Daisoujou'},
    {ingredients:['Metatron','Asura'],result:'Alilat'},
    {ingredients:['Mara','Futsunushi'],result:'Thor'},
    {ingredients:['Pisaca','Nidhoggr'],result:null},
    {ingredients:['Jack Frost','Regent'],result:null},
    {ingredients:['Orpheus','Apsaras','Pixie'],result:null},
    {ingredients:['Orpheus','Thanatos'],result:'Messiah',kind:'special'},
    {ingredients:['Rangda','Barong'],result:'Shiva',kind:'special'}
  ]
  for(const item of fixtures)await fuse(page,'p3r',item.ingredients,item.result,item.kind??'normal',item.level)
  await fuse(page,'p5',['Orpheus','Thanatos'],'Siegfried','normal')
  await fuse(page,'p5r',['Orpheus','Thanatos'],'Hanuman','normal')
  await page.getByRole('combobox',{name:'Recipe target'}).selectOption('Orpheus Telos')
  await page.locator('.recipe-list button').first().click()
  const group=['Thanatos','Asura','Chi You','Metatron','Helel','Messiah']
  const chosen=await Promise.all(group.map((_,i)=>page.getByRole('combobox',{name:'Ingredient '+(i+1)}).inputValue()))
  expect(chosen.sort()).toEqual(group.sort())
  await expect(button(page,'Add ingredient')).toHaveCount(0)
  const special=page.waitForResponse(r=>r.url().endsWith('/api/games/p3r/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click()
  expect(await (await special).json()).toMatchObject({result:'Orpheus Telos',kind:'special'})
  await expect(page.locator('.outcome')).toContainText('Orpheus Telos')
})

test('published Reload ordinary inheritance and strict progression are separate from P5',async({page})=>{
  const allowed=async(version:string,target:string)=>{
    const response=await page.request.get('/api/games/'+version+'/allowed-skills?target='+encodeURIComponent(target))
    expect(response.status()).toBe(200)
    return await response.json() as string[]
  }
  expect(await allowed('p3r','Jack Frost')).toContain('Bufu')
  expect(await allowed('p3r','Jack Frost')).not.toContain('Agi')
  expect(await allowed('p3r','Futsunushi')).toContain('Power Slash')
  expect(await allowed('p3r','Futsunushi')).toContain('Megido')
  expect(await allowed('p3r','Futsunushi')).not.toContain('Dia')
  expect(await allowed('p3r','Satan')).toContain('Black Viper')
  expect(await allowed('p3r','Orpheus')).not.toContain('Black Viper')
  expect(await allowed('p3r','Orpheus')).toContain('Unshaken Will')
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.goto('/#/p3r/tree/Orpheus')
  await expect(policy(page)).toHaveValue('progression')
  await expect(inspector(page).getByRole('heading',{name:'Recipes (0/3 usable)',exact:true})).toBeVisible()
  await expect(nodes(page)).toHaveCount(1)
  await button(page,'Optimize route').click()
  await expect(inspector(page).getByText(en['error.noLowerRoute'],{exact:false})).toBeVisible()
  await expect(policy(page)).toHaveValue('progression')
  await button(page,'Available (0)').click()
  const inv=page.getByRole('dialog',{name:'Available ingredients'})
  for(const name of ['Slime','Legion']){
    await inv.getByRole('searchbox',{name:'Find ingredients'}).fill(name)
    await inv.getByRole('checkbox',{name:new RegExp('^'+name+'(?:\\s|$)')}).check()
  }
  await inv.getByRole('button',{name:'Use selection (2)',exact:true}).click()
  const supplied=recipe(page,'Slime','Legion')
  await expect(supplied).toBeEnabled()
  await supplied.click()
  for(const name of ['Slime','Legion']){
    const leaf=tree(page).locator('.vc-node').filter({has:button(page,'Open '+name)})
    await expect(leaf).toContainText('Available from inventory')
    await expect(leaf.getByRole('button',{name:/Expand|Collapse|Show recipes/})).toHaveCount(0)
  }
  const plan=page.waitForResponse(r=>r.url().endsWith('/api/games/p3r/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const result=await plan
  expect(result.status()).toBe(200)
  expect(await result.json()).toMatchObject({missing:[],operations:1,steps:[expect.objectContaining({result:'Orpheus',ingredients:expect.arrayContaining(['Slime','Legion'])})]})
  await expect(nodes(page)).toHaveCount(3)
  await expect(tree(page).locator('.vc-node.loop')).toHaveCount(0)
  await button(page,'Available (2)').click()
  await inv.getByRole('button',{name:'Clear',exact:true}).click()
  await inv.getByRole('button',{name:'Use selection (0)',exact:true}).click()
  await expect(supplied).toBeDisabled()
  await expect(nodes(page)).toHaveCount(1)
  await policy(page).selectOption('classic')
  await expect(supplied).toBeEnabled()
  await supplied.click()
  await button(page,'Expand Slime').click()
  const recursive=recipe(page,'Orpheus','Legion')
  await expect(recursive).toBeDisabled()
  await expect(recursive).toContainText('Would require Orpheus earlier in this branch.')
  await expect(recipe(page,'Apsaras','Ara Mitama')).toBeEnabled()
  await expect(tree(page).locator('.vc-node.loop')).toHaveCount(0)
  await fuse(page,'p3r',['Orpheus','Legion'],'Slime','normal')
})

test('published Reload all four languages preserve native aliases/keys and mobile affordances',async({page},info)=>{
  await page.goto('/#/p3r/compendium/Orpheus')
  const data=await catalog(page,'p3r')
  const orpheus=data.entities.find(e=>e.name==='Orpheus')!
  let current:Locale='en'
  for(const locale of ['en','ru','ja','ko'] as Locale[]){
    const m=language[locale]
    if(locale!==current)await languageTo(page,current,locale)
    await expect(page.locator('html')).toHaveAttribute('lang',locale)
    await expect(page.locator('.dossier h1')).toHaveText(locale==='ja'?orpheus.name_ja!:'Orpheus')
    await assertGrid(page,names.map(name=>m[('element.'+name) as MessageKey]))
    await expect(grid(page).filter({has:page.locator('dt',{hasText:m['element.Fire']})})).toHaveAttribute('data-response','resist')
    if(locale==='ja')await expect(page.locator('.dossier .japanese')).toHaveText('Orpheus')
    await expect(page.getByText(m['source.coverageNotice'],{exact:true})).toBeVisible()
    await page.getByRole('navigation',{name:m['nav.main']}).getByRole('button',{name:m['nav.build'],exact:true}).click()
    await expect(page.getByText(m['build.ordinaryInheritanceScope'],{exact:true})).toBeVisible()
    await assertGrid(page,names.map(name=>m[('element.'+name) as MessageKey]))
    await page.goto('/#/p3r/compendium/Orpheus')
    await expect(page.locator('html')).toHaveAttribute('lang',locale)
    await expect(page.locator('.dossier h1')).toBeVisible()
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-reload-actual-desktop.png')})
    current=locale
  }
  const phone=await page.context().newPage()
  try{
    await phone.setViewportSize({width:390,height:844})
    await phone.goto('/#/p3r/compendium/Orpheus')
    await expect(phone.locator('html')).toHaveAttribute('lang','ko')
    await assertGrid(phone,names.map(name=>ko[('element.'+name) as MessageKey]))
    expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
    if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('ko-reload-actual-phone.png'),fullPage:true})
  }finally{await phone.close()}
})

test('actual published triple edition account records and locale preferences remain independent',async({page})=>{
  test.setTimeout(120_000)
  await page.goto('/#/p5r/compendium/Orpheus')
  await button(page,'Sign in').click()
  const modal=page.getByRole('dialog')
  await modal.getByRole('button',{name:'Create account',exact:true}).click()
  const id=randomUUID()
  await modal.getByLabel('Display name').fill('Three editions')
  await modal.getByLabel('Email').fill(id+'@example.com')
  await modal.getByLabel('Password').fill('Test-only-'+id)
  async function register(){
    const pending=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST')
    await modal.locator('button.primary').click()
    return pending
  }
  let registered=await register()
  if(registered.status()===429){
    // Full suites share one loopback peer; respect the actual rate limiter.
    const wait=Number(registered.headers()['retry-after'])
    expect(wait).toBeGreaterThan(0)
    expect(wait).toBeLessThanOrEqual(60)
    await page.waitForTimeout((wait+1)*1000)
    registered=await register()
  }
  expect(registered.status()).toBe(201)
  await expect(button(page,'Profile')).toHaveText('Three editions')
  const user=await(await page.request.get('/api/me')).json()
  const headers={'X-Velvet':'1','X-Velvet-Expected-User':String(user.id)}
  const prefs=await page.request.patch('/api/me',{headers,data:{preferences:{game:'p3r',locale:'en'}}})
  expect(prefs.status()).toBe(200)
  await page.reload()
  for(const [edition,level] of [['p5r',26],['p5',26],['p3r',1]] as const){
    await page.goto('/#/'+edition+'/compendium/Orpheus')
    await expect(page.locator('.poster .level')).toHaveText('Lv. '+level)
    await page.getByRole('searchbox',{name:'Search Personas'}).fill('Orpheus')
    const mark=button(page,'Owned Orpheus')
    await expect(mark).toHaveAttribute('aria-pressed','false')
    await mark.click()
    await expect(mark).toHaveAttribute('aria-pressed','true')
    await nav(page,'Build Planner').click()
    await page.getByLabel('Build name').fill('Same title across editions')
    await button(page,'Save build').click()
    await expect(button(page,'Update build')).toBeVisible()
    await nav(page,'Fusion Tree').click()
    await button(page,'Save plan').click()
    const save=page.getByRole('dialog',{name:'Save fusion plan'})
    await save.getByLabel('Plan name').fill('Same title across editions')
    await save.getByRole('button',{name:'Save plan',exact:true}).click()
    await expect(page.locator('.snapshot')).toContainText('Same title across editions')
  }
  const records=await(await page.request.get('/api/records')).json()
  expect(records).toHaveLength(9)
  for(const edition of ['p5r','p5','p3r']){
    expect(records.filter((r:{game:string})=>r.game===edition)).toEqual(expect.arrayContaining([
      expect.objectContaining({game:edition,kind:'owned',entity:'Orpheus'}),
      expect.objectContaining({game:edition,kind:'build',entity:'Orpheus',title:'Same title across editions'}),
      expect.objectContaining({game:edition,kind:'plan',entity:'Orpheus',title:'Same title across editions'})
    ]))
  }
  expect(new Set(records.map((r:{id:string})=>r.id)).size).toBe(9)
  await languageTo(page,'en','ru')
  const stored=await(await page.request.get('/api/me')).json()
  expect(stored.preferences).toMatchObject({game:'p3r',locale:'ru'})
  await page.goto('/#/p5r/compendium/Orpheus')
  await expect(page.locator('html')).toHaveAttribute('lang','ru')
  expect(await(await page.request.get('/api/records')).json()).toEqual(records)
})


