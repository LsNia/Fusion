import {expect,test,type Page,type APIRequestContext} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {en,type MessageKey,type Messages} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

// Actual PS2 release integration using the five-edition disposable API. The
// successful candidate/release API responses must be real, not intercepted.
type Entity={name:string;name_ja?:string;level:number;arcana:string;stats:number[];elems:string[];skills:Record<string,number>;trait:string;treasure:boolean;special:boolean;condition?:string;source_id:string}
type Recipe={result:string;ingredients:string[];kind:string;condition?:string}
type Catalog={entities:Entity[];skills:{name:string;element:string;transferable:boolean;unique:string;cost:string;source_id:string}[];sources:{id:string;status:string;notes:string;conflicts:string}[];metadata:{default_persona:string;affinity_elements:string[];affinity_codes:Record<string,string>;skill_elements:string[];features:Record<string,boolean>;source_only:string[];inheritance_scope:string;source_id:string;max_ingredients:number}}
type Paged={recipes:Recipe[];total:number;offset:number;limit:number;next_offset:number|null;basis:'base_levels'}
type Preferred={recipe:Recipe|null;eligible_total:number;basis:'base_levels'}
type Plan={missing:string[];operations:number;steps:Recipe[]}
type Locale='en'|'ru'|'ja'|'ko'
const base='/api/games/p4',world='Izanagi-no-Okami'
const elements=['phys','fire','ice','electric','wind','light','dark','almighty']
const labels=['Phys','Fire','Ice','Elec','Wind','Light','Dark','Almighty']
const arcana=['Fool','Magician','Priestess','Empress','Emperor','Hierophant','Lovers','Chariot','Justice','Hermit','Fortune','Strength','Hanged','Death','Temperance','Devil','Tower','Star','Moon','Sun','Judgement','World']
const localeMessages:Record<Locale,Messages>={en,ru,ja,ko}
const native={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const headers={'X-Velvet':'1'}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const nav=(page:Page,name:string)=>page.getByRole('navigation',{name:'Main'}).getByRole('button',{name,exact:true})
const grid=(page:Page)=>page.locator('.affinities .match')
const inspector=(page:Page)=>page.getByRole('complementary',{name:'Route details'})
const nodes=(page:Page)=>page.locator('.vc-tree .react-flow__node')
const policy=(page:Page)=>page.getByRole('combobox',{name:'Recipe policy'})
const rankKey=(r:Recipe)=>JSON.stringify([...r.ingredients].sort())

test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))
async function catalog(request:APIRequestContext,edition='p4'):Promise<Catalog>{
  const res=await request.get('/api/games/'+edition+'/catalog');expect(res.status()).toBe(200);return res.json()
}
async function languageTo(page:Page,from:Locale,to:Locale){
  await button(page,localeMessages[from]['common.language']).click()
  await page.getByRole('dialog',{name:localeMessages[from]['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+native[to]+'(?:\\s+'+to.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',to)
}
async function assertGrid(page:Page,locale:Locale='en'){
  await expect(grid(page).locator('dt')).toHaveText(labels.map(n=>localeMessages[locale][('element.'+n) as MessageKey]))
  expect(await grid(page).evaluateAll(rows=>rows.map(r=>r.getAttribute('data-element')))).toEqual(elements)
}
async function fuse(request:APIRequestContext,ingredients:string[],result:string|null,current_levels?:number[],kind='normal',edition='p4'){
  const response=await request.post('/api/games/'+edition+'/fuse',{headers,data:{ingredients,...(current_levels!==undefined?{current_levels}:{})}})
  expect(response.status(),JSON.stringify({edition,ingredients,current_levels})).toBe(result===null?422:200)
  if(result){const r:Recipe=await response.json();expect(r).toMatchObject({result,kind});expect([...r.ingredients].sort()).toEqual([...ingredients].sort());return r}
}
async function invalid(request:APIRequestContext,data:unknown,edition='p4'){
  const response=await request.post('/api/games/'+edition+'/fuse',{headers,data});expect(response.status(),JSON.stringify({edition,data})).toBe(422)
}
async function allowed(request:APIRequestContext,target:string,edition='p4'):Promise<string[]>{
  const response=await request.get('/api/games/'+edition+'/allowed-skills',{params:{target}});expect(response.status()).toBe(200);return response.json()
}
async function recipePage(request:APIRequestContext,target:string,offset=0,limit=100,edition='p4'):Promise<Paged>{
  const response=await request.get('/api/games/'+edition+'/recipes',{params:{target,offset,limit}});expect(response.status()).toBe(200)
  const data:Paged=await response.json();expect(data).toMatchObject({offset,limit,basis:'base_levels'})
  expect(data.recipes).toHaveLength(Math.max(0,Math.min(limit,data.total-offset)))
  expect(data.next_offset).toBe(offset+data.recipes.length<data.total?offset+data.recipes.length:null)
  expect(data.recipes.every(r=>r.result===target)).toBe(true);return data
}
async function allRecipes(request:APIRequestContext,target:string):Promise<Recipe[]>{
  const rows:Recipe[]=[];let offset=0,total=-1
  for(;;){const p=await recipePage(request,target,offset,200);if(total<0)total=p.total;expect(p.total).toBe(total);rows.push(...p.recipes);if(p.next_offset===null)break;expect(p.next_offset).toBeGreaterThan(offset);offset=p.next_offset}
  expect(rows).toHaveLength(total);expect(new Set(rows.map(rankKey)).size).toBe(total);return rows
}
async function preferred(request:APIRequestContext,target:string,owned:string[],lineage:string[],mode:'classic'|'progression'):Promise<Preferred>{
  const response=await request.post(base+'/recipes/preferred',{headers,data:{target,owned,lineage,mode}});expect(response.status()).toBe(200);const p:Preferred=await response.json();expect(p.basis).toBe('base_levels');return p
}
// Deliberately independent TS ranking oracle over every actual API page.
function oraclePreferred(rows:Recipe[],entities:Entity[],target:string,ownedNames:string[],lineage:string[],mode:'classic'|'progression'){
  const index=new Map(entities.map(e=>[e.name,e]));const owned=new Set(ownedNames)
  if(lineage.length>1&&owned.has(target))return {recipe:null,eligible_total:0}
  const valid=rows.filter(r=>r.ingredients.every(n=>owned.has(n)||(!lineage.includes(n)&&(mode==='classic'||index.get(n)!.level<index.get(target)!.level))))
  const score=(r:Recipe)=>{const miss=r.ingredients.filter(n=>!owned.has(n)).map(n=>index.get(n)!);return [Math.max(0,...miss.map(e=>e.level)),miss.reduce((s,e)=>s+e.level,0),miss.flatMap(e=>e.stats).reduce((s,n)=>s+n,0),miss.length]}
  const best=mode==='classic'?valid[0]:valid.map((recipe,order)=>({recipe,order,score:score(recipe)})).sort((a,b)=>a.score[0]-b.score[0]||a.score[1]-b.score[1]||a.score[2]-b.score[2]||a.score[3]-b.score[3]||a.order-b.order)[0]?.recipe
  return {recipe:best??null,eligible_total:valid.length}
}

test('original P4 actual separate metadata and randomized donor scope, no Golden alias',async({page},info)=>{
  test.setTimeout(120_000)
  const data=await catalog(page.request),golden=await catalog(page.request,'p4g')
  const games=await(await page.request.get('/api/games')).json()
  expect(games.filter((g:{available:boolean})=>g.available).map((g:{id:string})=>g.id).sort()).toEqual(['p1-ps1','p1-psp','p2-ep','p2-is','p3','p3-fes','p3p','p3r','p4','p4g','p5','p5r','p5s'])
  expect(data.entities).toHaveLength(187);expect(data.skills).toHaveLength(275);expect(data.entities.filter(e=>e.special)).toHaveLength(17)
  expect(data.skills.filter(s=>s.transferable)).toHaveLength(261);expect(data.skills.filter(s=>s.unique)).toHaveLength(11)
  expect(data.sources).toHaveLength(51);expect(data.sources.filter(s=>s.status==='Conflicting')).toHaveLength(38)
  expect(data.entities.find(e=>e.name==='Izanagi')).toMatchObject({level:1,stats:[3,2,2,3,2],elems:['-','-','-','rs','wk','s50','nu','-']})
  expect(data.entities.find(e=>e.name==='Ishtar')?.skills.Maziodyne).toBe(72)
  expect(golden.entities.find(e=>e.name==='Ishtar')?.skills.Maziodyne).toBe(73)
  expect(data.entities.find(e=>e.name==='Fortuna')?.skills).toMatchObject({'Auto-Sukukaja':39,'Wind Boost':40})
  expect(golden.entities.find(e=>e.name==='Fortuna')?.skills).toMatchObject({'Auto-Sukukaja':40,'Wind Boost':41})
  expect(data.skills.find(s=>s.name==='Unshaken Will')).toMatchObject({unique:'Asura',transferable:false})
  expect(golden.skills.find(s=>s.name==='Unshaken Will')).toMatchObject({unique:'',transferable:false})
  for(const [name,p4,p4g] of [['Megido','18 SP','15 SP'],['Megidola','32 SP','24 SP'],['Black Viper','64 SP','48 SP'],['Morning Star','72 SP','55 SP']]){
    expect(data.skills.find(s=>s.name===name)?.cost).toBe(p4);expect(golden.skills.find(s=>s.name===name)?.cost).toBe(p4g)
  }
  expect(data.entities.reduce((sum,e)=>sum+Object.keys(e.skills).length,0)).toBe(1276)
  expect(new Set(data.entities.map(e=>e.arcana))).toEqual(new Set(arcana))
  expect(data.entities.every(e=>!e.trait&&!e.treasure)).toBe(true)
  expect(data.metadata).toMatchObject({default_persona:'Izanagi',affinity_elements:elements,
    affinity_codes:{'-':'neutral',wk:'weak',rs:'resist',nu:'null',rp:'repel',ab:'drain',s50:'neutral_50'},
    skill_elements:[...elements,'ailment','healing','support','passive'],
    features:{traits:false,treasures:false,skill_cards:false,heart_items:false,theurgy:false,fusion_forecast:false,accidents:false,randomized_inheritance:false},
    source_only:['fusion_forecast','accidents','randomized_inheritance'],inheritance_scope:'ordinary_native_donor',max_ingredients:12
  })
  expect(data.sources.some(s=>s.id===data.metadata.source_id)).toBe(true)
  expect(golden.entities).toHaveLength(205);expect(golden.metadata.source_only).toContain('skill_cards')
  expect(data.entities.some(e=>e.arcana==='Aeon'||e.arcana==='Jester')).toBe(false)
  const originalNames=new Set(data.entities.map(e=>e.name))
  expect(golden.entities.filter(e=>!originalNames.has(e.name)).map(e=>e.name).sort()).toEqual(['Ame-no-Uzume','Baphomet','Chernobog','Gurr','Kaguya','Kingu','Kumbhanda','Kushinada-Hime','Lakshmi','Loa','Magatsu-Izanagi','Narcissus','Pale Rider','Quetzalcoatl','Raja Naga','Sati','Seiten Taisei','Take-Minakata'].sort())
  expect(data.entities.filter(e=>!golden.entities.some(g=>g.name===e.name))).toEqual([])
  const w=data.entities.find(e=>e.name===world)!,gw=golden.entities.find(e=>e.name===world)!
  expect(data.sources.find(s=>s.id==='p4-world')?.notes).toContain('nonregistrable')
  expect(data.sources.find(s=>s.id==='p4-world')?.notes).toContain('cannot inherit skills')
  expect(w.condition).toContain('July 12')
  expect(w).toBeTruthy();expect(w).toMatchObject({level:91,arcana:'World',stats:[80,80,80,80,80],elems:['rs','rs','rs','rs','rs','s50','s50','-'],skills:{Megidolaon:0,'Victory Cry':0,'Angelic Grace':0,'Mind Charge':0,Agidyne:92,Bufudyne:93,Ziodyne:94,Garudyne:95,'Fire Amp':96,'Ice Amp':97,'Elec Amp':98,'Wind Amp':99}})
  const nativeWorld=Object.keys(w.skills).sort(),originalAllowed=await allowed(page.request,world),goldenAllowed=await allowed(page.request,world,'p4g')
  expect(nativeWorld).toHaveLength(12)
  expect([...originalAllowed].sort()).toEqual(nativeWorld)
  expect(goldenAllowed.length).toBeGreaterThan(Object.keys(gw.skills).length)
  await fuse(page.request,[world,'Izanagi'],null)
  await fuse(page.request,[world,'Izanagi','Jack Frost'],null)
  await page.goto('/#/p4/compendium')
  await expect(page.locator('.dossier h1')).toHaveText('Izanagi')
  await expect(page.locator('.app')).toHaveAttribute('data-game','p4')
  await expect(page.locator('.app')).toHaveAttribute('data-theme','game')
  await expect(page.locator('.dossier .portrait.p4-screen-mark')).toBeVisible()
  await expect(page.locator('.dossier .portrait.golden-mark')).toHaveCount(0)
  await assertGrid(page)
  const originalTheme=await page.locator('.poster').evaluate(e=>getComputedStyle(e).backgroundColor)
  expect(originalTheme).toBe('rgb(228, 164, 73)')
  await page.goto('/#/p4g/compendium/Izanagi');await expect(page.locator('.dossier .portrait.golden-mark')).toBeVisible()
  expect(await page.locator('.poster').evaluate(e=>getComputedStyle(e).backgroundColor)).not.toBe(originalTheme)
  await page.goto('/#/p4/compendium/'+encodeURIComponent(world));await expect(page.locator('.dossier h1')).toHaveText(world)
  await button(page,en['catalog.legend']).click()
  await expect(page.getByText(en['catalog.originalP4AffinityNeutral50'],{exact:false})).toBeVisible()
  await expect(page.getByText(en['catalog.affinityNeutral50'],{exact:false})).toHaveCount(0)
  await expect(page.locator('.trait-strip').getByText('Trait',{exact:true})).toHaveCount(0)
  await expect(page.locator('.trait-strip').getByText('Inherits',{exact:true})).toHaveCount(0)
  let current:Locale='en'
  for(const locale of ['en','ru','ja','ko'] as Locale[]){
    const m=localeMessages[locale];if(locale!==current)await languageTo(page,current,locale);current=locale
    await expect(page.locator('.dossier h1')).toHaveText(locale==='ja'?w.name_ja!:world)
    await assertGrid(page,locale)
    if(locale==='ja')await expect(page.locator('.dossier .japanese')).toHaveText(world)
    if(locale==='ru'){expect(await page.locator('.affinities .match[data-response="resist"] dd').count()).toBe(w.elems.filter(x=>x==='rs').length);for(const dd of await page.locator('.affinities .match[data-response="resist"] dd').all()){
      await expect(dd.locator('[aria-hidden="true"]')).toHaveText('Сопр.');await expect(dd).toHaveAttribute('title','Сопротивление');expect(await dd.ariaSnapshot()).toContain('Сопротивление')
    }}
    await page.getByRole('navigation',{name:m['nav.main']}).getByRole('button',{name:m['nav.build'],exact:true}).click()
    await expect(page.getByText(m['build.originalP4InheritanceScope'],{exact:true})).toBeVisible()
    await expect(page.getByText(m['build.goldenInheritanceScope'],{exact:true})).toHaveCount(0)
    await assertGrid(page,locale)
    await page.goto('/#/p4/compendium/'+encodeURIComponent(world));await expect(page.locator('.dossier h1')).toBeVisible()
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-original-p4-world.png')})
  }
  const phone=await page.context().newPage()
  try{await phone.setViewportSize({width:390,height:844});await phone.goto('/#/p4/compendium/'+encodeURIComponent(world));await expect(phone.locator('html')).toHaveAttribute('lang','ko');await assertGrid(phone,'ko');expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('ko-original-p4-world-phone.png'),fullPage:true})}finally{await phone.close()}
  await languageTo(page,'ko','en');await nav(page,'Collection').click();await expect(page.getByText(en['catalog.goldenPlanningInventory'],{exact:true})).toBeVisible();await page.goto('/#/p4/compendium/'+encodeURIComponent(world));await button(page,'Preferences').click();await page.getByLabel('Velvet Room theme').check();await button(page,'Save preferences').click();await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet');expect(await page.locator('.poster').evaluate(e=>getComputedStyle(e).backgroundColor)).not.toBe(originalTheme)
})

test('original P4 missing or invalid randomized profile fails closed rather than borrowing Golden',async({page})=>{
  const original=await catalog(page.request)
  for(const defect of ['missing','randomized'] as const){
    const malformed=JSON.parse(JSON.stringify(original))
    if(defect==='missing')delete malformed.metadata;else malformed.metadata.features.randomized_inheritance=true
    await page.route('**/api/games/p4/catalog',route=>route.fulfill({json:malformed}))
    await page.goto('/#/p4/compendium')
    await expect(page.getByText(en['error.editionMetadata'],{exact:true})).toBeVisible()
    await expect(grid(page)).toHaveCount(0);await expect(page.locator('.dossier')).toHaveCount(0)
    expect(await catalog(page.request)).toEqual(original)
    await page.unroute('**/api/games/p4/catalog');await page.goto('/#/p4g/compendium/Izanagi');await expect(page.locator('.dossier h1')).toHaveText('Izanagi')
  }
})

test('actual five-edition account marks, plans, builds and locale remain independent',async({page})=>{
  test.setTimeout(180_000)
  await page.goto('/#/p4/compendium/Jack%20Frost')
  await button(page,'Sign in').click();const modal=page.getByRole('dialog');await modal.getByRole('button',{name:'Create account',exact:true}).click()
  const id=randomUUID();await modal.getByLabel('Display name').fill('Five editions');await modal.getByLabel('Email').fill(id+'@example.com');await modal.getByLabel('Password').fill('Test-only-'+id)
  async function register(){const p=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST');await modal.locator('button.primary').click();return p}
  let signed=await register();if(signed.status()===429){const wait=Number(signed.headers()['retry-after']);expect(wait).toBeGreaterThan(0);expect(wait).toBeLessThanOrEqual(60);await page.waitForTimeout((wait+1)*1000);signed=await register()}
  expect(signed.status()).toBe(201)
  const user=await(await page.request.get('/api/me')).json();const authHeaders={...headers,'X-Velvet-Expected-User':String(user.id)}
  const prefs=await page.request.patch('/api/me',{headers:authHeaders,data:{preferences:{game:'p4',locale:'en'}}});expect(prefs.status()).toBe(200);await page.reload()
  for(const [edition,level] of [['p5r',11],['p5',11],['p3r',8],['p4g',16],['p4',16]] as const){
    await page.goto('/#/'+edition+'/compendium/Jack%20Frost');await expect(page.locator('.poster .level')).toHaveText('Lv. '+level)
    await page.getByRole('searchbox',{name:'Search Personas'}).fill('Jack Frost');const mark=button(page,'Owned Jack Frost');await expect(mark).toHaveAttribute('aria-pressed','false');await mark.click();await expect(mark).toHaveAttribute('aria-pressed','true')
    await nav(page,'Build Planner').click();await page.getByLabel('Build name').fill('Same title across five');await button(page,'Save build').click();await expect(button(page,'Update build')).toBeVisible()
    await nav(page,'Fusion Tree').click();await button(page,'Save plan').click();const save=page.getByRole('dialog',{name:'Save fusion plan'});await save.getByLabel('Plan name').fill('Same title across five');await save.getByRole('button',{name:'Save plan',exact:true}).click();await expect(page.locator('.snapshot')).toContainText('Same title across five')
  }
  const records=await(await page.request.get('/api/records')).json();expect(records).toHaveLength(15)
  for(const edition of ['p5r','p5','p3r','p4g','p4'])expect(records.filter((r:{game:string})=>r.game===edition)).toEqual(expect.arrayContaining([
    expect.objectContaining({game:edition,kind:'owned',entity:'Jack Frost'}),expect.objectContaining({game:edition,kind:'build',entity:'Jack Frost',title:'Same title across five'}),expect.objectContaining({game:edition,kind:'plan',entity:'Jack Frost',title:'Same title across five'})
  ]))
  expect(new Set(records.map((r:{id:string})=>r.id)).size).toBe(15)
  await languageTo(page,'en','ru');const stored=await(await page.request.get('/api/me')).json();expect(stored.preferences).toMatchObject({game:'p4',locale:'ru'})
  await page.goto('/#/p4g/compendium/Jack%20Frost');await expect(page.locator('html')).toHaveAttribute('lang','ru');expect(await(await page.request.get('/api/records')).json()).toEqual(records)
  // Original World must reject a nonnative donor skill even though the same
  // entity name has a different inheritance rule in Golden.
  const nativeWorld=await allowed(page.request,world,'p4'),goldenWorld=await allowed(page.request,world,'p4g')
  const foreign=goldenWorld.find(name=>!nativeWorld.includes(name))!;expect(foreign).toBeTruthy()
  const denied=await page.request.post('/api/records',{headers:authHeaders,data:{game:'p4',kind:'build',entity:world,title:'Invalid PS2 inheritance',payload:{skills:[foreign]}}})
  expect(denied.status()).toBe(422);expect(await denied.json()).toMatchObject({detail:'A skill is unavailable for this Persona.'});expect(await(await page.request.get('/api/records')).json()).toEqual(records)
  const validOriginal=await page.request.post('/api/records',{headers:authHeaders,data:{game:'p4',kind:'build',entity:world,title:'Native PS2 World',payload:{skills:[nativeWorld[0]]}}})
  expect(validOriginal.status()).toBe(201)
  const validGolden=await page.request.post('/api/records',{headers:authHeaders,data:{game:'p4g',kind:'build',entity:world,title:'Golden World donor',payload:{skills:[foreign]}}})
  expect(validGolden.status()).toBe(201)
  const finalRecords=await(await page.request.get('/api/records')).json();expect(finalRecords).toHaveLength(17)
  expect(finalRecords).toEqual(expect.arrayContaining(records))
})

// Source-backed direct/triangle differences, exact World fixed set, full global
// pagination and current-level UI tests will be added from the final verified
// P4 snapshot and independent engine fixtures before any candidate run.


const worldIngredients=['Izanagi','Sandman','Nata Taishi','Girimehkala','Norn','Okuninushi','Orthrus','Kartikeya','Mithra','Tzitzimitl','Cu Chulainn','Legion']
const fillIngredient=(page:Page,i:number,name:string)=>page.getByRole('combobox',{name:'Ingredient '+i,exact:true}).selectOption(name)
const recipeButton=(page:Page,r:Recipe)=>page.locator('.recipe-list button').filter({has:page.locator('strong',{hasText:r.ingredients.join(' + ')})})

test('original PS2 exact trio order/current-level/tie examples and strict request validation',async({request})=>{
  // Original PS2 Wikidot level ordering and 2008 published in-game tie.
  await fuse(request,['Taotie','Abaddon'],'Cu Chulainn')
  await fuse(request,['Abaddon','Taotie'],'Cu Chulainn')
  await fuse(request,['Cu Chulainn','Gorgon','Yatsufusa'],'Kali')
  await fuse(request,['Valkyrie','Anzu','Slime'],'Anubis')
  await fuse(request,['Valkyrie','Anzu','Slime'],'Gurr',undefined,'normal','p4g')
  await fuse(request,['Valkyrie','Anzu','Slime'],'Taotie',[16,15,2])
  await fuse(request,['Valkyrie','Anzu','Slime'],'Taotie',[16,15,2],'normal','p4g')
  await fuse(request,['Jack Frost','Narcissus'],null)
  await fuse(request,['Jack Frost','Narcissus'],'King Frost',undefined,'normal','p4g')
  await fuse(request,['Izanagi','Saki Mitama','Jack Frost'],'Legion')
  await fuse(request,['Izanagi','Saki Mitama','Jack Frost'],'Legion',[1,11,16])
  await fuse(request,['Izanagi','Saki Mitama','Jack Frost'],'Yaksini',[20,12,18])
  await fuse(request,['Jack Frost','Izanagi','Saki Mitama'],'Yaksini',[18,20,12])
  await fuse(request,['Saki Mitama','Jack Frost','Izanagi'],'Yaksini',[12,18,20])
  await fuse(request,['Lilith','Ganesha','Kurama Tengu'],'Hariti',[57,57,54])
  await fuse(request,['Ganesha','Kurama Tengu','Lilith'],'Hariti',[57,54,57])
  const triple=['Izanagi','Saki Mitama','Jack Frost']
  for(const current_levels of [[0,11,16],[1,10,16],[1,11,100],[1,11],[1,11,16,20],[1.5,11,16],[true,11,16],['1',11,16]])await invalid(request,{ingredients:triple,current_levels})
  await invalid(request,{ingredients:triple,current_levels:[1,11,16],level:1})
  await invalid(request,{ingredients:triple,level:1})
  await invalid(request,{ingredients:triple.slice(0,2),current_levels:[1,11,16]})
  await invalid(request,{ingredients:['Izanagi','Izanagi','Jack Frost']})
  await invalid(request,{ingredients:['Izanagi','Raoul','Jack Frost']})
  // The three Golden-uncertain operands do not exist on the original roster;
  // rejection here is unknown ingredients, never the Golden-specific exception.
  for(const name of ['Chernobog','Seiten Taisei','Magatsu-Izanagi']){const res=await request.post(base+'/fuse',{headers,data:{ingredients:['Atavaka',name]}});expect(res.status()).toBe(422);expect((await res.json()).detail).not.toBe('This fusion result is not yet verified.')}
  await invalid(request,{ingredients:['Izanagi','Saki Mitama','Jack Frost','Slime']})
  await invalid(request,{ingredients:[]})
  const data=await catalog(request)
  await invalid(request,{ingredients:data.entities.slice(0,13).map(e=>e.name)})
  for(const edition of ['p5r','p5','p3r'])await invalid(request,{ingredients:worldIngredients},edition)
  for(const edition of ['p5r','p5','p3r']){
    const response=await request.get('/api/games/'+edition+'/recipes',{params:{target:'Jack Frost'}});expect(response.status()).toBe(200);expect(Array.isArray(await response.json())).toBe(true)
  }
  expect((await recipePage(request,world,0,100)).basis).toBe('base_levels')
  // Confirm all 12 exact World recipes are fixed, not a 12-way ordinary rule.
  const reverse=await allRecipes(request,world);expect(reverse).toHaveLength(1);expect(reverse[0].kind).toBe('special');expect([...reverse[0].ingredients].sort()).toEqual([...worldIngredients].sort())
  await fuse(request,worldIngredients,world,undefined,'special');await fuse(request,[...worldIngredients].reverse(),world,undefined,'special')
  await invalid(request,{ingredients:worldIngredients.slice(0,11)})
  await invalid(request,{ingredients:worldIngredients,current_levels:[91,91,91]})
})

test('original PS2 calculator shows current-level trio and fixed twelve, preserving distinct Golden transport',async({page},info)=>{
  await page.goto('/#/p4/fusion/Legion');await expect(page.getByRole('heading',{name:'Fusion calculator'})).toBeVisible()
  await fillIngredient(page,1,'Izanagi');await fillIngredient(page,2,'Saki Mitama')
  await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  await button(page,'Add ingredient').click();await fillIngredient(page,3,'Jack Frost')
  for(const [name,baseLevel] of [['Izanagi',1],['Saki Mitama',11],['Jack Frost',16]] as const){
    const input=page.getByRole('spinbutton',{name:'Current level of '+name});await expect(input).toHaveAttribute('min',String(baseLevel));await expect(input).toHaveAttribute('max','99')
  }
  async function calculate(expected:string,levels?:number[]){
    const pending=page.waitForResponse(r=>r.url().endsWith(base+'/fuse')&&r.request().method()==='POST');await button(page,'Calculate fusion').click();const response=await pending
    expect(response.status()).toBe(200);expect(await response.json()).toMatchObject({result:expected});expect(response.request().postDataJSON().ingredients).toEqual(['Izanagi','Saki Mitama','Jack Frost'])
    if(levels)expect(response.request().postDataJSON().current_levels).toEqual(levels);else expect(response.request().postDataJSON().current_levels).toBeUndefined()
    await expect(page.locator('.outcome')).toContainText(expected)
  }
  await calculate('Legion')
  for(const [name,level] of [['Izanagi',20],['Saki Mitama',12],['Jack Frost',18]] as const)await page.getByRole('spinbutton',{name:'Current level of '+name}).fill(String(level))
  await calculate('Yaksini',[20,12,18])
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('ps2-current-level-triangle.png')})
  await fillIngredient(page,2,'Slime');await expect(page.getByRole('spinbutton',{name:'Current level of Izanagi'})).toHaveValue('');await expect(page.locator('.outcome')).toHaveCount(0)
  await fillIngredient(page,2,'Saki Mitama');await calculate('Legion')
  await page.goto('/#/p4/fusion/'+encodeURIComponent(world));await expect(page.locator('.recipe-list button')).toHaveCount(1);await page.locator('.recipe-list button').first().click()
  const chosen=await Promise.all(worldIngredients.map((_,i)=>page.getByRole('combobox',{name:'Ingredient '+(i+1),exact:true}).inputValue()));expect(chosen.sort()).toEqual([...worldIngredients].sort())
  await expect(button(page,'Add ingredient')).toHaveCount(0);await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  const worldReq=page.waitForResponse(r=>r.url().endsWith(base+'/fuse')&&r.request().method()==='POST');await button(page,'Calculate fusion').click();const result=await worldReq
  expect(result.status()).toBe(200);expect(await result.json()).toMatchObject({result:world,kind:'special'});expect(result.request().postDataJSON().current_levels).toBeUndefined();await expect(page.locator('.outcome')).toContainText(world)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('ps2-world12-calculator.png'),fullPage:true})
  await page.setViewportSize({width:1440,height:900});await page.emulateMedia({reducedMotion:'reduce'});await button(page,'Open fusion tree').click();await expect(policy(page)).toHaveValue('progression');await expect(nodes(page)).toHaveCount(13)
  await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0);await button(page,'Fit all branches').click()
  await expect.poll(()=>page.evaluate(()=>{const c=document.querySelector('.vc-canvas')!.getBoundingClientRect();return [...document.querySelectorAll('.vc-tree .react-flow__node')].every(node=>{const r=node.getBoundingClientRect();return r.left>=c.left-8&&r.top>=c.top-8&&r.right<=c.right+8&&r.bottom<=c.bottom+8})})).toBe(true)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('ps2-world12-tree.png')})
  const inv=page.getByRole('dialog',{name:'Available ingredients'});await page.getByRole('button',{name:/^Available \(\d+\)$/}).click()
  for(const name of worldIngredients){await inv.getByRole('searchbox',{name:'Find ingredients'}).fill(name);await inv.getByRole('checkbox',{name:new RegExp('^'+name+'(?:\\s|$)')}).check()}
  await inv.getByRole('button',{name:'Use selection (12)',exact:true}).click();await expect(page.locator('.vc-tree .vc-terminal')).toHaveCount(12)
  for(const mode of ['progression','classic'] as const){
    const response=await page.request.post(base+'/optimize',{headers,data:{target:world,owned:worldIngredients,mode}});expect(response.status()).toBe(200);const plan:Plan=await response.json();expect(plan).toMatchObject({missing:[],operations:1});expect(plan.steps).toHaveLength(1);expect(plan.steps[0].ingredients.slice().sort()).toEqual([...worldIngredients].sort());await fuse(page.request,plan.steps[0].ingredients,world,undefined,'special')
  }
  const plan=page.waitForResponse(r=>r.url().endsWith(base+'/optimize')&&r.request().method()==='POST');await button(page,'Optimize route').click();expect((await plan).status()).toBe(200);await expect(inspector(page).getByRole('heading',{name:'Recommended route'})).toBeVisible();await expect(nodes(page)).toHaveCount(13)
  const phone=await page.context().newPage();try{await phone.setViewportSize({width:390,height:844});await phone.goto('/#/p4/fusion/'+encodeURIComponent(world));await expect(phone.locator('.recipe-list button')).toHaveCount(1);await phone.locator('.recipe-list button').first().click();await expect(phone.getByRole('combobox',{name:'Ingredient 12'})).toBeVisible();expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('ps2-world12-phone.png'),fullPage:true})}finally{await phone.close()}
})





test('original P4 genuinely disputed triangle cell is unverified without false substitute; current levels can leave it',async({page})=>{
  const triple=['Ukobach','Omoikane','Taotie']
  for(const [ingredients,current_levels] of [
    [triple,undefined], [triple,[3,7,35]], [['Taotie','Ukobach','Omoikane'],[35,3,7]], [['Omoikane','Taotie','Ukobach'],[7,35,3]],
  ] as [string[],number[]|undefined][]){
    const result=await page.request.post(base+'/fuse',{headers,data:{ingredients,...(current_levels!==undefined?{current_levels}:{})}})
    expect(result.status()).toBe(422);expect(await result.json()).toMatchObject({detail:'This fusion result is not yet verified.'})
  }
  await fuse(page.request,triple,'High Pixie',undefined,'normal','p4g')
  await fuse(page.request,triple,'Ares',[3,36,35]);await fuse(page.request,['Taotie','Omoikane','Ukobach'],'Ares',[35,36,3])
  await fuse(page.request,triple,'Power',[36,7,35])
  // Raised-level variants are not base-order reverse or optimizer recipes.
  for(const target of ['High Pixie','Ares','Power']){
    const recipes=await allRecipes(page.request,target)
    expect(recipes.some(r=>rankKey(r)===JSON.stringify([...triple].sort()))).toBe(false)
  }
  await page.goto('/#/p4/fusion/Ares')
  await fillIngredient(page,1,'Ukobach');await fillIngredient(page,2,'Omoikane');await button(page,'Add ingredient').click();await fillIngredient(page,3,'Taotie')
  const pending=page.waitForResponse(r=>r.url().endsWith(base+'/fuse')&&r.request().method()==='POST');await button(page,'Calculate fusion').click();const refused=await pending
  expect(refused.status()).toBe(422);await expect(page.getByText(en['error.unverifiedFusionResult'],{exact:true})).toBeVisible();await expect(page.locator('.outcome')).toHaveCount(0)
  await languageTo(page,'en','ru');await expect(page.getByText(ru['error.unverifiedFusionResult'],{exact:true})).toBeVisible();await languageTo(page,'ru','en')
  await page.getByRole('spinbutton',{name:'Current level of Omoikane'}).fill('36')
  const good=page.waitForResponse(r=>r.url().endsWith(base+'/fuse')&&r.request().method()==='POST');await button(page,'Calculate fusion').click();const response=await good
  expect(response.status()).toBe(200);expect(await response.json()).toMatchObject({result:'Ares'});expect(response.request().postDataJSON().current_levels).toEqual([3,36,35]);await expect(page.locator('.outcome')).toContainText('Ares')
  const snapshot=await catalog(page.request);const source=snapshot.sources.find(s=>s.id==='p4-rules')!
  expect(source.status).toBe('Conflicting')
  await button(page,en['catalog.dataSources']).click();const card=page.getByRole('dialog',{name:en['catalog.dataSources']}).locator('.source').filter({has:page.getByRole('link',{name:'p4-rules',exact:true})})
  await expect(card).toContainText(source.notes);await expect(card).toContainText(source.conflicts)
})

const thor='Thor',thorOwned=['Throne','Uriel','Yoshitsune'],thorTotal=13928
const pager=(page:Page)=>page.getByRole('navigation',{name:en['fusion.recipePages']})
const pageRange=(page:Page,first:number,last:number,total:number)=>page.getByText(en['fusion.recipePageRange'].replace('{first}',String(first)).replace('{last}',String(last)).replace('{total}',String(total)),{exact:true})
const treeIngredientNames=async(page:Page)=>nodes(page).evaluateAll(rows=>rows.filter(r=>/^r\.\d+$/.test(r.getAttribute('data-id')||'')).map(r=>r.querySelector('.vc-tile-main strong')!.textContent!.trim()).sort())

test('original P4 full reverse pagination and exact preferred are independent from Golden',async({request})=>{
  test.setTimeout(120_000)
  const data=await catalog(request);const start=Date.now();const all=await allRecipes(request,thor)
  test.info().annotations.push({type:'actual-qa-metric',description:'Original all 13,928 Thor routes in 200-row API pages: '+(Date.now()-start)+'ms'})
  expect(all).toHaveLength(thorTotal);const first=await recipePage(request,thor);expect(first.recipes).toEqual(all.slice(0,100));expect(first.next_offset).toBe(100)
  const second=await recipePage(request,thor,100,100);expect(second.recipes).toEqual(all.slice(100,200))
  const last=await recipePage(request,thor,13927,100);expect(last.recipes).toHaveLength(1);expect(last.next_offset).toBeNull();expect([...last.recipes[0].ingredients].sort()).toEqual([...thorOwned].sort())
  expect((await recipePage(request,thor,thorTotal,100)).recipes).toEqual([]);expect((await recipePage(request,thor,999999,100)).recipes).toEqual([])
  const anubis=await recipePage(request,'Anubis',28400,100);expect(anubis.total).toBe(28435);expect(anubis.recipes).toHaveLength(35);expect(anubis.next_offset).toBeNull()
  const lastAnubis=await recipePage(request,'Anubis',28434,100);expect([...lastAnubis.recipes[0].ingredients].sort()).toEqual(['Vishnu','Xiezhai','Yoshitsune'])
  const anubisPreferred=await preferred(request,'Anubis',['Vishnu','Xiezhai','Yoshitsune'],['Anubis'],'progression');expect(anubisPreferred).toMatchObject({recipe:lastAnubis.recipes[0],eligible_total:12364})
  for(const params of [{target:thor,offset:-1,limit:100},{target:thor,offset:0,limit:0},{target:thor,offset:0,limit:201}])expect((await request.get(base+'/recipes',{params})).status()).toBe(422)
  for(const [owned,lineage,mode] of [[[],[thor],'classic'],[[],[thor],'progression'],[thorOwned,[thor],'progression'],[[],['Throne',thor],'classic'],[['Throne'],['Throne',thor],'progression'],[[thor],['Throne',thor],'progression']] as [string[],string[],'classic'|'progression'][]){
    const actual=await preferred(request,thor,owned,lineage,mode);expect(actual).toMatchObject(oraclePreferred(all,data.entities,thor,owned,lineage,mode))
  }
  const warm=Date.now(),global=await preferred(request,thor,thorOwned,[thor],'progression');test.info().annotations.push({type:'actual-qa-metric',description:'Original warm global preferred scan: '+(Date.now()-warm)+'ms'})
  expect(global).toMatchObject({recipe:last.recipes[0],eligible_total:1583,basis:'base_levels'});expect(first.recipes.some(r=>rankKey(r)===rankKey(global.recipe!))).toBe(false)
  const golden=await recipePage(request,thor,0,100,'p4g');expect(golden.total).toBe(18064)
  const goldenPreferred=await request.post('/api/games/p4g/recipes/preferred',{headers,data:{target:thor,owned:thorOwned,lineage:[thor],mode:'progression'}});expect(goldenPreferred.status()).toBe(200);expect(await goldenPreferred.json()).toMatchObject({eligible_total:2142})
  for(const body of [{target:thor,owned:[],lineage:['Throne'],mode:'classic'},{target:thor,owned:[],lineage:[thor,thor],mode:'classic'},{target:thor,owned:['Gurr'],lineage:[thor],mode:'classic'},{target:thor,owned:[],lineage:[thor],mode:'other'}])expect((await request.post(base+'/recipes/preferred',{headers,data:body})).status()).toBe(422)
  await fuse(request,global.recipe!.ingredients,thor)
  for(const mode of ['classic','progression'] as const){
    const res=await request.post(base+'/optimize',{headers,data:{target:thor,owned:thorOwned,mode}});expect(res.status()).toBe(200);const plan:Plan=await res.json();expect(plan).toMatchObject({missing:[],operations:1});expect(plan.steps).toHaveLength(1);expect([...plan.steps[0].ingredients].sort()).toEqual([...thorOwned].sort());await fuse(request,plan.steps[0].ingredients,thor)
  }
})

test('original P4 bounded recipe page and global preferred route outside first page in actual UI',async({page},info)=>{
  const first=await recipePage(page.request,thor,0,100),second=await recipePage(page.request,thor,100,100)
  const hidden=second.recipes.find(r=>r.ingredients.length===3&&first.recipes.every(f=>!f.ingredients.join(' ').toLowerCase().includes(r.ingredients.join(' ').toLowerCase())))!
  expect(hidden).toBeTruthy();await page.goto('/#/p4/fusion/'+thor)
  await expect(pageRange(page,1,100,thorTotal)).toBeVisible();await expect(page.locator('.recipe-list button')).toHaveCount(100)
  await expect(pager(page).getByRole('button',{name:en['fusion.previousPage']})).toBeDisabled()
  const filter=page.getByRole('searchbox',{name:'Filter recipes'});await filter.fill(hidden.ingredients.join(' '));await expect(page.getByText(en['fusion.noPageMatches'],{exact:true})).toBeVisible();await expect(page.getByText(en['fusion.noBaseRecipes'],{exact:false})).toHaveCount(0)
  await pager(page).getByRole('button',{name:en['fusion.nextPage']}).click();await expect(pageRange(page,101,200,thorTotal)).toBeVisible();await expect(recipeButton(page,hidden)).toBeVisible();await recipeButton(page,hidden).click()
  const chosen=await Promise.all(hidden.ingredients.map((_,i)=>page.getByRole('combobox',{name:'Ingredient '+(i+1),exact:true}).inputValue()));expect(chosen).toEqual(hidden.ingredients)
  await filter.fill('');await expect(page.locator('.recipe-list button')).toHaveCount(100)
  await pager(page).getByRole('button',{name:en['fusion.previousPage']}).click();await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  await page.goto('/#/p4/tree/'+thor);await expect(policy(page)).toHaveValue('progression');await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  await page.getByRole('button',{name:/^Available \(\d+\)$/}).click();const inv=page.getByRole('dialog',{name:'Available ingredients'})
  for(const name of thorOwned){await inv.getByRole('searchbox',{name:'Find ingredients'}).fill(name);await inv.getByRole('checkbox',{name:new RegExp('^'+name+'(?:\\s|$)')}).check()}
  await inv.getByRole('button',{name:'Use selection (3)',exact:true}).click()
  const pending=page.waitForResponse(r=>r.url().endsWith(base+'/recipes/preferred')&&r.request().method()==='POST'&&r.request().postDataJSON().target===thor)
  await button(page,'Reset').click();const response=await pending;expect(response.status()).toBe(200);expect(response.request().postDataJSON()).toMatchObject({target:thor,lineage:[thor],mode:'progression'});expect(response.request().postDataJSON().owned.sort()).toEqual([...thorOwned].sort())
  expect(await response.json()).toMatchObject({eligible_total:1583,recipe:{result:thor,ingredients:expect.arrayContaining(thorOwned)}})
  await expect(inspector(page).getByRole('heading',{name:'Recipes (1583/13928 usable)',exact:true})).toBeVisible()
  await expect(page.locator('.vc-selected-recipe')).toContainText(en['tree.selectedOutsidePage']);await expect(nodes(page)).toHaveCount(4);expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort());await expect(page.locator('.vc-tree .vc-terminal')).toHaveCount(3);await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('ps2-thor-global-preferred.png')})
  let calls=0;page.on('request',r=>{if(r.url().endsWith(base+'/recipes/preferred'))calls++})
  await pager(page).getByRole('button',{name:en['fusion.nextPage']}).click();await expect(pageRange(page,101,200,thorTotal)).toBeVisible();await expect(inspector(page).locator('.vc-recipes button')).toHaveCount(100);expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort());expect(calls).toBe(0)
  await inspector(page).getByRole('searchbox',{name:'Filter recipes'}).fill('nonexistent-ps2-query');await expect(inspector(page).getByText(en['fusion.noPageMatches'],{exact:true})).toBeVisible();await expect(inspector(page).getByText(en['tree.noLowerBranch'],{exact:false})).toHaveCount(0);await expect(inspector(page).getByRole('heading',{name:'Recipes (1583/13928 usable)',exact:true})).toBeVisible();expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort())
})

test('original P4 blocked progression is explicit and deliberate classic remains valid',async({page})=>{
  await page.goto('/#/p4/tree/Pixie');await expect(policy(page)).toHaveValue('progression');await expect(inspector(page).getByText(en['tree.noLowerBranch'],{exact:false})).toBeVisible();await expect(nodes(page)).toHaveCount(1)
  const pending=page.waitForResponse(r=>r.url().endsWith(base+'/optimize')&&r.request().method()==='POST');await button(page,'Optimize route').click();const denied=await pending;expect(denied.status()).toBe(422);expect(await denied.json()).toMatchObject({detail:'No lower-level fusion route is available.'});await expect(inspector(page).getByText(en['error.noLowerRoute'],{exact:false})).toBeVisible()
  await policy(page).selectOption('classic');const plan=page.waitForResponse(r=>r.url().endsWith(base+'/optimize')&&r.request().method()==='POST');await button(page,'Optimize route').click();const response=await plan;expect(response.status()).toBe(200);expect(response.request().postDataJSON().mode).toBe('classic');const result:Plan=await response.json();expect(result.operations).toBeGreaterThan(0)
  for(const step of result.steps)await fuse(page.request,step.ingredients,step.result,undefined,step.kind)
  await expect(inspector(page).getByRole('heading',{name:'Recommended route'})).toBeVisible();await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0)
})

