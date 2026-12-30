import { expect,test,type Page,type APIRequestContext } from '@playwright/test'

// Actual P4G release integration against the four-edition disposable API. These
// tests use the real API, never a successful intercepted/mocked response.
export type GoldenEntity={name:string;name_ja?:string;level:number;arcana:string;stats:number[];elems:string[];skills:Record<string,number>;trait:string;treasure:boolean;source_id:string}
export type GoldenRecipe={result:string;ingredients:string[];kind:string;condition?:string}
export type GoldenCatalog={entities:GoldenEntity[];skills:{name:string;element:string;transferable:boolean;source_id:string}[];sources:{id:string;status:string;notes:string}[];metadata:{default_persona:string;affinity_elements:string[];affinity_codes:Record<string,string>;skill_elements:string[];features:Record<string,boolean>;source_only:string[];inheritance_scope:string;source_id:string;max_ingredients:number}}
export type GoldenPage={recipes:GoldenRecipe[];total:number;offset:number;limit:number;next_offset:number|null;basis:'base_levels'}
export type Preferred={recipe:GoldenRecipe|null;eligible_total:number;basis:'base_levels'}
export type GoldenPlan={missing:string[];operations:number;steps:GoldenRecipe[]}
export const GOLDEN='/api/games/p4g'
export const world='Izanagi-no-Okami'
export const worldIngredients=['Izanagi','Sandman','Nata Taishi','Girimehkala','Norn','Okuninushi','Orthrus','Kartikeya','Mithra','Tzitzimitl','Cu Chulainn','Legion']
export const elements=['phys','fire','ice','electric','wind','light','dark','almighty']
export const labels=['Phys','Fire','Ice','Elec','Wind','Light','Dark','Almighty']
const headers={'X-Velvet':'1'}
const key=(r:GoldenRecipe)=>JSON.stringify([...r.ingredients].sort())
export async function golden(request:APIRequestContext):Promise<GoldenCatalog>{
  const response=await request.get(GOLDEN+'/catalog')
  expect(response.status()).toBe(200)
  return response.json()
}
export async function pageOf(request:APIRequestContext,target:string,offset=0,limit=100):Promise<GoldenPage>{
  const response=await request.get(GOLDEN+'/recipes',{params:{target,offset,limit}})
  expect(response.status()).toBe(200)
  const data:GoldenPage=await response.json()
  expect(data).toMatchObject({offset,limit,basis:'base_levels'})
  expect(data.recipes.length).toBe(Math.max(0,Math.min(limit,data.total-offset)))
  expect(data.next_offset).toBe(offset+data.recipes.length<data.total?offset+data.recipes.length:null)
  expect(data.recipes.every(r=>r.result===target)).toBe(true)
  return data
}
export async function allRecipes(request:APIRequestContext,target:string):Promise<GoldenRecipe[]>{
  let offset=0,total=-1;const rows:GoldenRecipe[]=[]
  for(;;){
    const p=await pageOf(request,target,offset,200)
    if(total<0) total=p.total
    expect(p.total).toBe(total)
    rows.push(...p.recipes)
    if(p.next_offset===null)break
    expect(p.next_offset).toBeGreaterThan(offset);offset=p.next_offset
  }
  expect(rows).toHaveLength(total)
  expect(new Set(rows.map(key)).size).toBe(total)
  return rows
}
export async function preferred(request:APIRequestContext,target:string,owned:string[],lineage:string[],mode:'classic'|'progression'):Promise<Preferred>{
  const response=await request.post(GOLDEN+'/recipes/preferred',{headers,data:{target,owned,lineage,mode}})
  expect(response.status()).toBe(200)
  const p:Preferred=await response.json();expect(p.basis).toBe('base_levels')
  return p
}
export function oraclePreferred(rows:GoldenRecipe[],entities:GoldenEntity[],target:string,ownedNames:string[],lineage:string[],mode:'classic'|'progression'){
  const catalog=new Map(entities.map(e=>[e.name,e]));const owned=new Set(ownedNames)
  if(lineage.length>1&&owned.has(target))return {recipe:null,eligible_total:0}
  const targetLevel=catalog.get(target)!.level
  const valid=rows.filter(r=>r.ingredients.every(n=>owned.has(n)||(!lineage.includes(n)&&(mode==='classic'||catalog.get(n)!.level<targetLevel))))
  const score=(r:GoldenRecipe)=>{
    const miss=r.ingredients.filter(n=>!owned.has(n)).map(n=>catalog.get(n)!)
    return [Math.max(0,...miss.map(e=>e.level)),miss.reduce((s,e)=>s+e.level,0),miss.flatMap(e=>e.stats).reduce((s,n)=>s+n,0),miss.length]
  }
  const best=mode==='classic'?valid[0]:valid.map((recipe,order)=>({recipe,order,score:score(recipe)})).sort((a,b)=>a.score[0]-b.score[0]||a.score[1]-b.score[1]||a.score[2]-b.score[2]||a.score[3]-b.score[3]||a.order-b.order)[0]?.recipe
  return {recipe:best??null,eligible_total:valid.length}
}
export async function fuse(request:APIRequestContext,ingredients:string[],result:string|null,current_levels?:number[],kind='normal',edition='p4g'){
  const response=await request.post('/api/games/'+edition+'/fuse',{headers,data:{ingredients,...(current_levels!==undefined?{current_levels}:{})}})
  expect(response.status(),JSON.stringify({edition,ingredients,current_levels})).toBe(result===null?422:200)
  if(result!==null){
    const actual:GoldenRecipe=await response.json()
    expect(actual).toMatchObject({result,kind})
    expect([...actual.ingredients].sort()).toEqual([...ingredients].sort())
    return actual
  }
}
async function invalid(request:APIRequestContext,data:unknown,edition='p4g'){
  const response=await request.post('/api/games/'+edition+'/fuse',{headers,data})
  expect(response.status(),JSON.stringify({edition,data})).toBe(422)
}

test('Golden direct normal pairs, independent triple rank/levels and strict request validation',async({request})=>{
  test.setTimeout(120_000)
  await fuse(request,['Fortuna','Yoshitsune'],'Thor')
  await fuse(request,['Yoshitsune','Fortuna'],'Thor')
  await fuse(request,['Fortuna','Atropos'],'Lachesis')
  await fuse(request,['Fortuna','Atropos','Yoshitsune'],'Surt')
  await fuse(request,['Fortuna','Atropos','Yoshitsune'],'Yurlungur',[76,65,75])
  await fuse(request,['Valkyrie','Anzu','Slime'],'Gurr')
  await fuse(request,['Valkyrie','Anzu','Slime'],'Gurr',[8,15,2])
  await fuse(request,['Valkyrie','Anzu','Slime'],'Taotie',[16,15,2])
  // Positional values travel with their original ingredient, not sorted names.
  await fuse(request,['Slime','Anzu','Valkyrie'],'Taotie',[2,15,16])
  await fuse(request,['Anzu','Valkyrie','Slime'],'Taotie',[15,16,2])
  await fuse(request,['Jack Frost','Eligor','Berith'],'Legion',[18,13,16])
  await fuse(request,['Ukobach','Nozuchi','Yamata-no-Orochi'],'Alraune')
  await fuse(request,['Yamata-no-Orochi','Alraune','Ukobach'],'Girimehkala')
  await fuse(request,['Forneus','Nozuchi','Yamata-no-Orochi'],'Alraune')
  await fuse(request,['Clotho','Lachesis','Atropos'],'Norn',undefined,'special')
  await fuse(request,['Belial','Nebiros'],'Alice',undefined,'special')
  const triple=['Valkyrie','Anzu','Slime']
  for(const current_levels of [[7,15,2],[8,100,2],[8,15],[8,15,2,3],[8.5,15,2],[true,15,2],['8',15,2]])
    await invalid(request,{ingredients:triple,current_levels})
  await invalid(request,{ingredients:triple,current_levels:[8,15,2],level:8})
  await invalid(request,{ingredients:['Fortuna','Yoshitsune'],current_levels:[35,75]})
  await invalid(request,{ingredients:['Clotho','Lachesis','Atropos'],current_levels:[50,60,70]})
  await invalid(request,{ingredients:['Valkyrie','Valkyrie','Slime']})
  await invalid(request,{ingredients:['Valkyrie','Raoul','Slime']})
  await invalid(request,{ingredients:['Fortuna','Yoshitsune','Valkyrie','Anzu']})
  await invalid(request,{ingredients:[]})
  const data=await golden(request)
  await invalid(request,{ingredients:data.entities.slice(0,13).map(e=>e.name)})
  await invalid(request,{ingredients:triple,level:12})
  // Current levels and the 12-input ceiling must not leak into existing editions.
  await invalid(request,{ingredients:['Apsaras','Silky','Orpheus'],current_levels:[2,5,1]},'p3r')
  await invalid(request,{ingredients:['Belial','Nebiros'],current_levels:[68,63]},'p5')
  await invalid(request,{ingredients:['Belial','Nebiros'],current_levels:[82,74]},'p5r')
  for(const edition of ['p5r','p5','p3r'])await invalid(request,{ingredients:worldIngredients},edition)
})

test('Golden fixed 12-input World fusion, ordinary donor restrictions, and full replay',async({request})=>{
  const data=await golden(request)
  const entity=data.entities.find(e=>e.name===world)!
  expect(entity).toMatchObject({level:91,arcana:'World',stats:[80,80,80,80,80],elems:['rs','rs','rs','rs','rs','s50','s50','-']})
  expect(entity.name_ja).toBe('伊邪那岐大神')
  const rows=await allRecipes(request,world)
  expect(rows).toHaveLength(1)
  expect(rows[0].kind).toBe('special')
  expect([...rows[0].ingredients].sort()).toEqual([...worldIngredients].sort())
  await fuse(request,worldIngredients,world,undefined,'special')
  await fuse(request,[...worldIngredients].reverse(),world,undefined,'special')
  await invalid(request,{ingredients:worldIngredients.slice(0,11)})
  await invalid(request,{ingredients:worldIngredients,current_levels:[91,91,91]})
  await invalid(request,{ingredients:[world,'Izanagi']})
  const allowed=async(version:string,target:string)=>{
    const res=await request.get('/api/games/'+version+'/allowed-skills',{params:{target}})
    expect(res.status()).toBe(200);return await res.json() as string[]
  }
  expect(await allowed('p4g','Helel')).toContain('Morning Star')
  expect(await allowed('p4g','Izanagi')).not.toContain('Morning Star')
  expect(await allowed('p4g','Yoshitsune')).toContain('Heat Riser')
  expect(await allowed('p4g','Izanagi')).not.toContain('Heat Riser')
  expect(await allowed('p4g','Asura')).toContain('Unshaken Will')
  expect(await allowed('p4g','Izanagi')).not.toContain('Unshaken Will')
  for(const mode of ['classic','progression'] as const){
    const response=await request.post(GOLDEN+'/optimize',{headers,data:{target:world,owned:worldIngredients,mode}})
    expect(response.status()).toBe(200)
    const plan:GoldenPlan=await response.json()
    expect(plan).toMatchObject({missing:[],operations:1})
    expect(plan.steps).toHaveLength(1)
    expect([...plan.steps[0].ingredients].sort()).toEqual([...worldIngredients].sort())
    await fuse(request,plan.steps[0].ingredients,world,undefined,'special')
  }
})

// A concrete target/inventory from independently checked candidate evidence
// will be added to test full pagination and the global preferred oracle here.

import { randomUUID } from 'node:crypto'
import { en,type MessageKey,type Messages } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ja } from '../src/i18n/ja'
import { ko } from '../src/i18n/ko'

type Locale='en'|'ru'|'ja'|'ko'
const languages:Record<Locale,Messages>={en,ru,ja,ko}
const native={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const nav=(page:Page,name:string)=>page.getByRole('navigation',{name:'Main'}).getByRole('button',{name,exact:true})
const grid=(page:Page)=>page.locator('.affinities .match')
const nodes=(page:Page)=>page.locator('.vc-tree .react-flow__node')
const inspector=(page:Page)=>page.getByRole('complementary',{name:'Route details'})
const policy=(page:Page)=>page.getByRole('combobox',{name:'Recipe policy'})
const escaped=(str:string)=>str.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
const fillIngredient=(page:Page,i:number,name:string)=>page.getByRole('combobox',{name:'Ingredient '+i}).selectOption(name)
const recipeButton=(page:Page,recipe:GoldenRecipe)=>page.locator('.recipe-list button').filter({has:page.locator('strong',{hasText:recipe.ingredients.join(' + ')})})
async function languageTo(page:Page,from:Locale,to:Locale){
  await button(page,languages[from]['common.language']).click()
  await page.getByRole('dialog',{name:languages[from]['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+native[to]+'(?:\\s+'+to.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',to)
}
async function assertGrid(page:Page,locale:Locale='en'){
  await expect(grid(page).locator('dt')).toHaveText(labels.map(n=>languages[locale][('element.'+n) as MessageKey]))
  expect(await grid(page).evaluateAll(rows=>rows.map(r=>r.getAttribute('data-element')))).toEqual(elements)
}
async function fillOwned(page:Page,values:string[]){
  await page.getByRole('button',{name:/^Available \(\d+\)$/}).click()
  const inv=page.getByRole('dialog',{name:'Available ingredients'})
  for(const name of values){
    await inv.getByRole('searchbox',{name:'Find ingredients'}).fill(name)
    await inv.getByRole('checkbox',{name:new RegExp('^'+escaped(name)+'(?:\\s|$)')}).check()
  }
  await inv.getByRole('button',{name:new RegExp('^Use selection \\('+values.length+'\\)$')}).click()
  await expect(inv).not.toBeVisible()
}
// Block unrelated browser traffic. Actual local API calls remain unmodified.
test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))

test('Golden real metadata, exact affinity coefficient, locale/theme and mobile display',async({page},info)=>{
  const catalog=await golden(page.request)
  const games=await(await page.request.get('/api/games')).json()
  expect(games.filter((g:{available:boolean})=>g.available).map((g:{id:string})=>g.id).sort()).toEqual(['p1-ps1','p1-psp','p2-ep','p2-is','p3','p3-fes','p3p','p3r','p4','p4g','p5','p5r','p5s'])
  expect(catalog.entities).toHaveLength(205)
  expect(catalog.skills).toHaveLength(277)
  expect(catalog.skills.filter(skill=>skill.transferable)).toHaveLength(263)
  expect(catalog.sources).toHaveLength(20)
  expect(catalog.sources.find(s=>s.id==='p4g-rules')).toMatchObject({status:'Conflicting'})
  expect(catalog.entities.every(e=>!e.trait&&!e.treasure)).toBe(true)
  expect(catalog.metadata).toMatchObject({default_persona:'Izanagi',affinity_elements:elements,
    affinity_codes:{'-':'neutral',wk:'weak',rs:'resist',nu:'null',rp:'repel',ab:'drain',s50:'neutral_50'},
    skill_elements:[...elements,'ailment','healing','support','passive'],
    features:{traits:false,treasures:false,skill_cards:false,heart_items:false,theurgy:false,fusion_forecast:false,accidents:false},
    source_only:['skill_cards','fusion_forecast','accidents'],inheritance_scope:'ordinary_native_donor',max_ingredients:12
  })
  expect(catalog.sources.some(s=>s.id===catalog.metadata.source_id)).toBe(true)
  await page.goto('/#/p4g/compendium')
  await expect(page.locator('.dossier h1')).toHaveText('Izanagi')
  await expect(page.locator('.app')).toHaveAttribute('data-game','p4g')
  await expect(page.locator('.dossier .poster')).toHaveCSS('background-color','rgb(244, 212, 91)')
  await expect(page.locator('.dossier .portrait.golden-mark')).toBeVisible()
  await page.goto('/#/p4g/compendium/'+encodeURIComponent(world))
  await expect(page.locator('.dossier h1')).toHaveText(world)
  await expect(page.locator('.poster .level')).toHaveText('Lv. 91')
  await assertGrid(page)
  for(const type of ['light','dark']){
    const match=grid(page).filter({has:page.locator('dt',{hasText:type==='light'?'Light':'Dark'})})
    await expect(match).toHaveAttribute('data-response','neutral_50')
    await expect(match.locator('dd')).toHaveText(en['affinity.neutral50Short'])
    await expect(match.locator('dd')).toHaveAttribute('title',en['affinity.neutral50'])
  }
  await button(page,en['catalog.legend']).click()
  await expect(page.getByText(en['catalog.affinityNeutral50'],{exact:false})).toBeVisible()
  await expect(page.locator('.trait-strip').getByText('Trait',{exact:true})).toHaveCount(0)
  await expect(page.locator('.trait-strip').getByText('Inherits',{exact:true})).toHaveCount(0)
  await page.getByRole('searchbox',{name:'Search Personas'}).fill(world)
  await button(page,'More filters').click()
  const resistant=page.getByRole('combobox',{name:'Resistance or better'})
  await resistant.selectOption('phys')
  await expect(button(page,'View '+world)).toBeVisible()
  await resistant.selectOption('light')
  await expect(button(page,'View '+world)).toHaveCount(0)
  await resistant.selectOption('')
  await expect(page.getByRole('combobox',{name:'Collection status or type'}).locator('option[value="treasure"]')).toHaveCount(0)
  await expect(page.getByText(en['source.coverageNotice'],{exact:true})).toBeVisible()
  for(const [i,locale] of (['en','ru','ja','ko'] as Locale[]).entries()){
    if(i)await languageTo(page,(['en','ru','ja','ko'] as Locale[])[i-1],locale)
    const m=languages[locale]
    await expect(page.locator('.dossier h1')).toHaveText(locale==='ja'?'伊邪那岐大神':world)
    await assertGrid(page,locale)
    await expect(grid(page).filter({has:page.locator('dt',{hasText:m['element.Light']})})).toHaveAttribute('data-response','neutral_50')
    if(locale==='ja')await expect(page.locator('.dossier .japanese')).toHaveText(world)
    await page.getByRole('navigation',{name:m['nav.main']}).getByRole('button',{name:m['nav.build'],exact:true}).click()
    await expect(page.getByText(m['build.goldenInheritanceScope'],{exact:true})).toBeVisible()
    await assertGrid(page,locale)
    await page.goto('/#/p4g/compendium/'+encodeURIComponent(world))
    await expect(page.locator('.dossier h1')).toBeVisible()
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-golden-profile.png')})
  }
  const phone=await page.context().newPage()
  try{
    await phone.setViewportSize({width:390,height:844})
    await phone.goto('/#/p4g/compendium/'+encodeURIComponent(world))
    await expect(phone.locator('html')).toHaveAttribute('lang','ko')
    await assertGrid(phone,'ko')
    expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
    // Long canonical Golden World name and the rotated film frame retain a
    // separate column at 390px. A few pixels allow the rotated frame edge.
    const gap=await phone.evaluate(()=>{
      const heading=document.querySelector('.dossier .poster h1')!.getBoundingClientRect()
      const frame=document.querySelector('.dossier .poster .portrait.golden-mark.big')!.getBoundingClientRect()
      return frame.left-heading.right
    })
    expect(gap).toBeGreaterThanOrEqual(-3)
    if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('ko-golden-phone.png'),fullPage:true})
  }finally{await phone.close()}
  await languageTo(page,'ko','en')
  await button(page,'Preferences').click()
  await page.getByLabel('Velvet Room theme').check()
  await button(page,'Save preferences').click()
  await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet')
  await expect(page.locator('.poster')).not.toHaveCSS('background-color','rgb(244, 212, 91)')
  await page.goto('/#/p3r/compendium/Orpheus')
  await expect(page.locator('.poster .level')).toHaveText('Lv. 1')
  await expect(grid(page)).toHaveCount(10)
  await expect(grid(page).locator('dt')).toHaveText(['Slash','Strike','Pierce','Fire','Ice','Elec','Wind','Light','Dark','Almighty'])
})

test('Golden current-level controls change actual triple result and clear stale level state',async({page},info)=>{
  await page.goto('/#/p4g/fusion/Gurr')
  await expect(page.getByRole('heading',{name:'Fusion calculator'})).toBeVisible()
  await fillIngredient(page,1,'Valkyrie');await fillIngredient(page,2,'Anzu')
  await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  await button(page,'Add ingredient').click();await fillIngredient(page,3,'Slime')
  for(const [name,base] of [['Valkyrie',8],['Anzu',15],['Slime',2]] as const){
    const input=page.getByRole('spinbutton',{name:'Current level of '+name})
    await expect(input).toHaveAttribute('min',String(base));await expect(input).toHaveAttribute('max','99')
  }
  async function calculate(expected:string,levels?:number[]){
    const pending=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/fuse')&&r.request().method()==='POST')
    await button(page,'Calculate fusion').click()
    const response=await pending;expect(response.status()).toBe(200)
    expect(await response.json()).toMatchObject({result:expected})
    expect(response.request().postDataJSON().ingredients).toEqual(['Valkyrie','Anzu','Slime'])
    if(levels)expect(response.request().postDataJSON().current_levels).toEqual(levels)
    await expect(page.locator('.outcome')).toContainText(expected)
  }
  await calculate('Gurr')
  await page.getByRole('spinbutton',{name:'Current level of Valkyrie'}).fill('16')
  await calculate('Taotie',[16,15,2])
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('golden-triple-current-level.png')})
  await fillIngredient(page,2,'Berith')
  await expect(page.getByRole('spinbutton',{name:'Current level of Valkyrie'})).toHaveValue('')
  await expect(page.locator('.outcome')).toHaveCount(0)
  await fillIngredient(page,2,'Anzu')
  await calculate('Gurr')
  await button(page,'Remove ingredient 3').click()
  await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  await page.goto('/#/p3r/fusion/Jack%20Frost')
  await fillIngredient(page,1,'Apsaras');await fillIngredient(page,2,'Silky')
  await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  const reload=page.waitForResponse(r=>r.url().endsWith('/api/games/p3r/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click();const response=await reload
  expect(response.status()).toBe(200);expect(await response.json()).toMatchObject({result:'Jack Frost'})
  expect(response.request().postDataJSON().current_levels).toBeUndefined()
})

test('Golden fixed recipe loads twelve controls and expands twelve real terminal branches',async({page},info)=>{
  await page.setViewportSize({width:1440,height:900});await page.emulateMedia({reducedMotion:'reduce'})
  await page.goto('/#/p4g/fusion/'+encodeURIComponent(world))
  await expect(page.locator('.recipe-list button')).toHaveCount(1)
  await page.locator('.recipe-list button').first().click()
  const chosen=await Promise.all(worldIngredients.map((_,i)=>page.getByRole('combobox',{name:'Ingredient '+(i+1),exact:true}).inputValue()))
  expect(chosen.sort()).toEqual([...worldIngredients].sort())
  await expect(button(page,'Add ingredient')).toHaveCount(0)
  await expect(page.getByRole('spinbutton',{name:/Current level of/})).toHaveCount(0)
  const pending=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click();const response=await pending
  expect(response.status()).toBe(200);expect(await response.json()).toMatchObject({result:world,kind:'special'})
  expect(response.request().postDataJSON().current_levels).toBeUndefined()
  await expect(page.locator('.outcome')).toContainText(world)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('golden-twelve-calculator.png'),fullPage:true})
  await button(page,'Open fusion tree').click()
  await expect(policy(page)).toHaveValue('progression')
  await expect(nodes(page)).toHaveCount(13)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await button(page,'Fit all branches').click()
  await expect.poll(()=>page.evaluate(()=>{
    const c=document.querySelector('.vc-canvas')!.getBoundingClientRect()
    return [...document.querySelectorAll('.vc-tree .react-flow__node')].every(node=>{const r=node.getBoundingClientRect();return r.left>=c.left-8&&r.top>=c.top-8&&r.right<=c.right+8&&r.bottom<=c.bottom+8})
  })).toBe(true)
  await fillOwned(page,worldIngredients)
  await expect(page.locator('.vc-tree .vc-terminal')).toHaveCount(12)
  const plan=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click();const planResult=await plan
  expect(planResult.status()).toBe(200);expect(await planResult.json()).toMatchObject({missing:[],operations:1})
  await expect(inspector(page).getByRole('heading',{name:'Recommended route'})).toBeVisible()
  await expect(nodes(page)).toHaveCount(13)
  await expect(page.locator('.vc-tree')).not.toHaveAttribute('data-revealing','true')
  await button(page,'Fit all branches').click()
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('golden-twelve-tree.png')})
  const phone=await page.context().newPage()
  try{
    await phone.setViewportSize({width:390,height:844})
    await phone.goto('/#/p4g/fusion/'+encodeURIComponent(world))
    await expect(phone.locator('.recipe-list button')).toHaveCount(1)
    await phone.locator('.recipe-list button').first().click()
    await expect(phone.getByRole('combobox',{name:'Ingredient 12'})).toBeVisible()
    expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
    if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath('golden-twelve-calculator-phone.png'),fullPage:true})
  }finally{await phone.close()}
})

test('Golden malformed profile fails closed rather than displaying another edition',async({page})=>{
  const original=await golden(page.request)
  const malformed=JSON.parse(JSON.stringify(original))
  delete malformed.metadata
  await page.route('**/api/games/p4g/catalog',route=>route.fulfill({json:malformed}))
  await page.goto('/#/p4g/compendium')
  await expect(page.getByText(en['error.editionMetadata'],{exact:true})).toBeVisible()
  await expect(grid(page)).toHaveCount(0)
  await expect(page.locator('.dossier')).toHaveCount(0)
  expect(await golden(page.request)).toEqual(original)
})

test('actual four-edition account records and language preference remain independent',async({page})=>{
  test.setTimeout(120_000)
  await page.goto('/#/p4g/compendium/Jack%20Frost')
  await button(page,'Sign in').click();const modal=page.getByRole('dialog')
  await modal.getByRole('button',{name:'Create account',exact:true}).click()
  const id=randomUUID();await modal.getByLabel('Display name').fill('Four editions');await modal.getByLabel('Email').fill(id+'@example.com');await modal.getByLabel('Password').fill('Test-only-'+id)
  async function register(){const p=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST');await modal.locator('button.primary').click();return p}
  let signed=await register()
  if(signed.status()===429){const wait=Number(signed.headers()['retry-after']);expect(wait).toBeGreaterThan(0);expect(wait).toBeLessThanOrEqual(60);await page.waitForTimeout((wait+1)*1000);signed=await register()}
  expect(signed.status()).toBe(201)
  const user=await(await page.request.get('/api/me')).json()
  const pref=await page.request.patch('/api/me',{headers:{...headers,'X-Velvet-Expected-User':String(user.id)},data:{preferences:{game:'p4g',locale:'en'}}})
  expect(pref.status()).toBe(200);await page.reload()
  for(const [edition,level] of [['p5r',11],['p5',11],['p3r',8],['p4g',16]] as const){
    await page.goto('/#/'+edition+'/compendium/Jack%20Frost')
    await expect(page.locator('.poster .level')).toHaveText('Lv. '+level)
    await page.getByRole('searchbox',{name:'Search Personas'}).fill('Jack Frost')
    const mark=button(page,'Owned Jack Frost');await expect(mark).toHaveAttribute('aria-pressed','false');await mark.click();await expect(mark).toHaveAttribute('aria-pressed','true')
    await nav(page,'Build Planner').click();await page.getByLabel('Build name').fill('Same title across four');await button(page,'Save build').click();await expect(button(page,'Update build')).toBeVisible()
    await nav(page,'Fusion Tree').click();await button(page,'Save plan').click();const save=page.getByRole('dialog',{name:'Save fusion plan'});await save.getByLabel('Plan name').fill('Same title across four');await save.getByRole('button',{name:'Save plan',exact:true}).click();await expect(page.locator('.snapshot')).toContainText('Same title across four')
  }
  const records=await(await page.request.get('/api/records')).json();expect(records).toHaveLength(12)
  for(const edition of ['p5r','p5','p3r','p4g'])expect(records.filter((r:{game:string})=>r.game===edition)).toEqual(expect.arrayContaining([
    expect.objectContaining({game:edition,kind:'owned',entity:'Jack Frost'}),expect.objectContaining({game:edition,kind:'build',entity:'Jack Frost',title:'Same title across four'}),expect.objectContaining({game:edition,kind:'plan',entity:'Jack Frost',title:'Same title across four'})
  ]))
  expect(new Set(records.map((r:{id:string})=>r.id)).size).toBe(12)
  await languageTo(page,'en','ru');const stored=await(await page.request.get('/api/me')).json();expect(stored.preferences).toMatchObject({game:'p4g',locale:'ru'})
  await page.goto('/#/p3r/compendium/Jack%20Frost');await expect(page.locator('html')).toHaveAttribute('lang','ru');expect(await(await page.request.get('/api/records')).json()).toEqual(records)
})



const thor='Thor'
const thorOwned=['Throne','Uriel','Yoshitsune']
const thorTotal=18064
const pager=(page:Page)=>page.getByRole('navigation',{name:en['fusion.recipePages']})
const pageRange=(page:Page,first:number,last:number,total:number)=>page.getByText(en['fusion.recipePageRange'].replace('{first}',String(first)).replace('{last}',String(last)).replace('{total}',String(total)),{exact:true})
const treeIngredientNames=async(page:Page)=>nodes(page).evaluateAll(rows=>rows.filter(r=>/^r\.\d+$/.test(r.getAttribute('data-id')||'')).map(r=>r.querySelector('.vc-tile-main strong')!.textContent!.trim()).sort())

test('Golden complete reverse pagination and preferred ranking use the full actual index',async({request})=>{
  test.setTimeout(120_000)
  const data=await golden(request)
  const t0=Date.now();const all=await allRecipes(request,thor)
  test.info().annotations.push({type:'actual-qa-metric',description:'All 18,064 Thor routes in 200-row API pages: '+(Date.now()-t0)+'ms'})
  expect(all).toHaveLength(thorTotal)
  expect(all.some(r=>r.ingredients.length===2&&r.ingredients.includes('Atavaka')&&r.ingredients.some(n=>disputed.includes(n)))).toBe(false)
  const first=await pageOf(request,thor)
  expect(first.recipes).toEqual(all.slice(0,100));expect(first.next_offset).toBe(100)
  const next=await pageOf(request,thor,100,100)
  expect(next.recipes).toEqual(all.slice(100,200))
  const last=await pageOf(request,thor,18063,100)
  expect(last.recipes).toHaveLength(1);expect(last.next_offset).toBeNull()
  expect([...last.recipes[0].ingredients].sort()).toEqual([...thorOwned].sort())
  expect((await pageOf(request,thor,thorTotal,100)).recipes).toEqual([])
  expect((await pageOf(request,thor,999999,100)).recipes).toEqual([])
  const anubis=await pageOf(request,'Anubis',31500,100)
  expect(anubis.total).toBe(31589);expect(anubis.recipes).toHaveLength(89);expect(anubis.next_offset).toBeNull()
  for(const params of [{target:thor,offset:-1,limit:100},{target:thor,offset:0,limit:0},{target:thor,offset:0,limit:201}])
    expect((await request.get(GOLDEN+'/recipes',{params})).status()).toBe(422)
  for(const e of ['p5r','p5','p3r']){
    const result=await request.get('/api/games/'+e+'/recipes',{params:{target:'Jack Frost'}})
    expect(result.status()).toBe(200);expect(Array.isArray(await result.json())).toBe(true)
  }
  for(const [owned,lineage,mode] of [
    [[],[thor],'classic'],[[],[thor],'progression'],[thorOwned,[thor],'progression'],
    [[],['Throne',thor],'classic'],[['Throne'],['Throne',thor],'progression'],[[thor],['Throne',thor],'progression']
  ] as [string[],string[],'classic'|'progression'][]){
    const actual=await preferred(request,thor,owned,lineage,mode)
    expect(actual).toMatchObject(oraclePreferred(all,data.entities,thor,owned,lineage,mode))
  }
  const start=Date.now();const global=await preferred(request,thor,thorOwned,[thor],'progression')
  test.info().annotations.push({type:'actual-qa-metric',description:'Warm global preferred scan: '+(Date.now()-start)+'ms'})
  expect(global).toMatchObject({recipe:last.recipes[0],eligible_total:2142,basis:'base_levels'})
  expect(first.recipes.some(r=>key(r)===key(global.recipe!))).toBe(false)
  for(const body of [
    {target:thor,owned:[],lineage:['Throne'],mode:'classic'},
    {target:thor,owned:[],lineage:[thor,thor],mode:'classic'},
    {target:thor,owned:['Raoul'],lineage:[thor],mode:'classic'},
    {target:thor,owned:[],lineage:[thor],mode:'other'}
  ])expect((await request.post(GOLDEN+'/recipes/preferred',{headers,data:body})).status()).toBe(422)
  await fuse(request,global.recipe!.ingredients,thor)
  for(const mode of ['classic','progression'] as const){
    const response=await request.post(GOLDEN+'/optimize',{headers,data:{target:thor,owned:thorOwned,mode}})
    expect(response.status()).toBe(200)
    const plan:GoldenPlan=await response.json();expect(plan).toMatchObject({missing:[],operations:1})
    expect(plan.steps).toHaveLength(1);expect([...plan.steps[0].ingredients].sort()).toEqual([...thorOwned].sort())
    await fuse(request,plan.steps[0].ingredients,thor)
  }
})

test('Golden page navigation is bounded, explicit page-only filtering and globally preferred Tree stays stable',async({page},info)=>{
  test.setTimeout(120_000)
  const first=await pageOf(page.request,thor,0,100)
  const second=await pageOf(page.request,thor,100,100)
  const hidden=second.recipes.find(r=>r.ingredients.length===3&&first.recipes.every(f=>!f.ingredients.join(' ').toLowerCase().includes(r.ingredients.join(' ').toLowerCase())))!
  expect(hidden).toBeTruthy()
  await page.goto('/#/p4g/fusion/'+thor)
  await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  await expect(page.locator('.recipe-list button')).toHaveCount(100)
  await expect(pager(page).getByRole('button',{name:en['fusion.previousPage']})).toBeDisabled()
  await expect(pager(page).getByRole('button',{name:en['fusion.nextPage']})).toBeEnabled()
  const filter=page.getByRole('searchbox',{name:'Filter recipes'})
  await filter.fill(hidden.ingredients.join(' '))
  await expect(page.getByText(en['fusion.noPageMatches'],{exact:true})).toBeVisible()
  await expect(page.getByText(en['fusion.noBaseRecipes'],{exact:false})).toHaveCount(0)
  await pager(page).getByRole('button',{name:en['fusion.nextPage']}).click()
  await expect(pageRange(page,101,200,thorTotal)).toBeVisible()
  await expect(filter).toHaveValue(hidden.ingredients.join(' '))
  await expect(recipeButton(page,hidden)).toBeVisible()
  await expect(page.locator('.recipe-list button')).toHaveCount(1)
  await recipeButton(page,hidden).click()
  const actual=await Promise.all(hidden.ingredients.map((_,i)=>page.getByRole('combobox',{name:'Ingredient '+(i+1),exact:true}).inputValue()))
  expect(actual).toEqual(hidden.ingredients)
  await filter.fill('');await expect(page.locator('.recipe-list button')).toHaveCount(100)
  await pager(page).getByRole('button',{name:en['fusion.previousPage']}).click()
  await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  await expect(page.locator('.recipe-list button')).toHaveCount(100)
  await page.goto('/#/p4g/tree/'+thor)
  await expect(policy(page)).toHaveValue('progression')
  await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  await fillOwned(page,thorOwned)
  // Valid current branches may survive inventory edits. Explicit Reset requests
  // the exact global default using the new inventory, rather than a page prefix.
  const chosen=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/recipes/preferred')&&r.request().method()==='POST'&&r.request().postDataJSON().target===thor)
  await button(page,'Reset').click();const response=await chosen
  expect(response.status()).toBe(200)
  expect(response.request().postDataJSON()).toMatchObject({target:thor,lineage:[thor],mode:'progression'})
  expect(response.request().postDataJSON().owned.sort()).toEqual([...thorOwned].sort())
  expect(await response.json()).toMatchObject({eligible_total:2142,recipe:{result:thor,ingredients:expect.arrayContaining(thorOwned)}})
  await expect(inspector(page).getByRole('heading',{name:'Recipes (2142/18064 usable)',exact:true})).toBeVisible()
  await expect(page.locator('.vc-selected-recipe')).toContainText(en['tree.selectedOutsidePage'])
  await expect(nodes(page)).toHaveCount(4);expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort())
  await expect(page.locator('.vc-tree .vc-terminal')).toHaveCount(3)
  await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('golden-thor-preferred-outside-page.png')})
  let preferredCalls=0;page.on('request',r=>{if(r.url().endsWith(GOLDEN+'/recipes/preferred'))preferredCalls++})
  await pager(page).getByRole('button',{name:en['fusion.nextPage']}).click()
  await expect(pageRange(page,101,200,thorTotal)).toBeVisible()
  expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort())
  await expect(inspector(page).locator('.vc-recipes button')).toHaveCount(100)
  await expect(page.locator('.vc-selected-recipe')).toBeVisible()
  expect(preferredCalls).toBe(0)
  await pager(page).getByRole('button',{name:en['fusion.previousPage']}).click()
  await expect(pageRange(page,1,100,thorTotal)).toBeVisible()
  expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort())
  // Page-local search must not replace the global recipe count or branch.
  await inspector(page).getByRole('searchbox',{name:'Filter recipes'}).fill('nonexistent-golden-query')
  await expect(inspector(page).getByText(en['fusion.noPageMatches'],{exact:true})).toBeVisible()
  await expect(inspector(page).getByText(en['tree.noLowerBranch'],{exact:false})).toHaveCount(0)
  await expect(inspector(page).getByRole('heading',{name:'Recipes (2142/18064 usable)',exact:true})).toBeVisible()
  expect(await treeIngredientNames(page)).toEqual([...thorOwned].sort())
})

test('Golden no lower plan remains explicit and independently valid classic is still available',async({page})=>{
  await page.goto('/#/p4g/tree/Pixie')
  await expect(policy(page)).toHaveValue('progression')
  await expect(inspector(page).getByText(en['tree.noLowerBranch'],{exact:false})).toBeVisible()
  await expect(nodes(page)).toHaveCount(1)
  const first=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click();const noRoute=await first
  expect(noRoute.status()).toBe(422);expect(await noRoute.json()).toMatchObject({detail:'No lower-level fusion route is available.'})
  await expect(inspector(page).getByText(en['error.noLowerRoute'],{exact:false})).toBeVisible()
  await policy(page).selectOption('classic')
  const second=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/optimize')&&r.request().method()==='POST')
  await button(page,'Optimize route').click();const actual=await second
  expect(actual.status()).toBe(200);const plan:GoldenPlan=await actual.json()
  expect(actual.request().postDataJSON().mode).toBe('classic')
  expect(plan.operations).toBeGreaterThan(0)
  for(const step of plan.steps)await fuse(page.request,step.ingredients,step.result,undefined,step.kind)
  await expect(inspector(page).getByRole('heading',{name:'Recommended route'})).toBeVisible()
  await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0)
})



const disputed=['Chernobog','Seiten Taisei','Magatsu-Izanagi']

test('Golden disputed Atavaka dyads refuse as unverified, not impossible or a substitute',async({page})=>{
  const data=await golden(page.request)
  const rulesSource=data.sources.find(s=>s.id==='p4g-rules')!
  expect(rulesSource.status).toBe('Conflicting')
  expect(rulesSource.notes).toContain('Three disputed cross-arcana self-output dyads excluded')
  for(const name of disputed){
    for(const ingredients of [['Atavaka',name],[name,'Atavaka']]){
      const response=await page.request.post(GOLDEN+'/fuse',{headers,data:{ingredients}})
      expect(response.status()).toBe(422)
      expect(await response.json()).toMatchObject({detail:'This fusion result is not yet verified.'})
    }
  }
  const atavaka=await allRecipes(page.request,'Atavaka')
  expect(atavaka.some(r=>r.ingredients.length===2&&r.ingredients.includes('Atavaka')&&r.ingredients.some(n=>disputed.includes(n)))).toBe(false)
  await page.goto('/#/p4g/fusion/Atavaka')
  await fillIngredient(page,1,'Atavaka');await fillIngredient(page,2,'Chernobog')
  const pending=page.waitForResponse(r=>r.url().endsWith(GOLDEN+'/fuse')&&r.request().method()==='POST')
  await button(page,'Calculate fusion').click();const denied=await pending
  expect(denied.status()).toBe(422)
  await expect(page.getByText(en['error.unverifiedFusionResult'],{exact:true})).toBeVisible()
  await expect(page.locator('.outcome')).toHaveCount(0)
  await languageTo(page,'en','ru')
  await expect(page.getByText(ru['error.unverifiedFusionResult'],{exact:true})).toBeVisible()
  await expect(page.locator('.outcome')).toHaveCount(0)
  await languageTo(page,'ru','en')
  await button(page,en['catalog.dataSources']).click()
  const sourceCard=page.getByRole('dialog',{name:en['catalog.dataSources']}).locator('.source').filter({has:page.getByRole('link',{name:'p4g-rules',exact:true})})
  await expect(sourceCard).toContainText(rulesSource.notes)
})

test('Golden initial empty-inventory progression chooses beyond page one without false no-route',async({page})=>{
  const p=await pageOf(page.request,'Jatayu',700,100)
  expect(p.total).toBe(29261)
  const choice=p.recipes[13]
  expect([...choice.ingredients].sort()).toEqual(['Fuu-Ki','Hanuman','Kushinada-Hime'])
  expect(await preferred(page.request,'Jatayu',[],['Jatayu'],'progression')).toMatchObject({recipe:choice,eligible_total:3618})
  const first=await pageOf(page.request,'Jatayu',0,100)
  expect(first.recipes.some(r=>key(r)===key(choice))).toBe(false)
  await page.goto('/#/p4g/tree/Jatayu')
  await expect(policy(page)).toHaveValue('progression')
  await expect(inspector(page).getByRole('heading',{name:'Recipes (3618/29261 usable)',exact:true})).toBeVisible()
  await expect(pageRange(page,1,100,29261)).toBeVisible()
  await expect(page.locator('.vc-selected-recipe')).toContainText(en['tree.selectedOutsidePage'])
  await expect(nodes(page)).toHaveCount(4)
  expect(await treeIngredientNames(page)).toEqual([...choice.ingredients].sort())
  await expect(inspector(page).getByText(en['tree.noLowerBranch'],{exact:false})).toHaveCount(0)
})



