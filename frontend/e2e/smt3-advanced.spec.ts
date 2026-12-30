import {expect,test,type Page,type Response} from '@playwright/test'
import {en} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

test.skip(process.env.FUSION_TEST_SMT3!=='1','Authorized SMT III data is required.')
async function choose(page:Page,label:string,value:string){
  const trigger=page.getByRole('combobox',{name:label,exact:true})
  await trigger.click()
  const list=page.getByRole('listbox',{name:label,exact:true})
  const search=page.locator('.smt3-choice.is-open input[type=search]')
  if(await search.count() && !['yes','no','?','natural'].includes(value))await search.fill(value)
  await list.locator('[data-choice-value="'+value+'"]').click()
  await expect(trigger).toHaveAttribute('aria-expanded','false')
}
const locales={en,ru,ja,ko}
type Dictionary=typeof en|typeof ru|typeof ja|typeof ko
const status=(page:Page)=>page.locator('.smt3-result').first()
const button=(page:Page,label:string)=>page.getByRole('button',{name:label,exact:true})
const response=(page:Page,path:string)=>page.waitForResponse(r=>r.url().includes('/api/games/smt3/advanced/'+path)&&r.request().method()==='POST')
async function ok(r:Response){expect(r.status(),await r.text()).toBe(200);return r.json()}
async function matadorState(page:Page,m:Dictionary,tree=false){
  const state=page.locator('.smt3-state').first()
  await state.getByLabel(m['smt3.phase'],{exact:true}).fill('1')
  if(!tree)await state.getByLabel(m['smt3.stones'],{exact:true}).fill('1')
  await state.getByLabel(m['smt3.protagonist'],{exact:true}).fill('99')
  const defeat=state.locator('details').first()
  await defeat.locator('summary').click()
  await defeat.getByRole('checkbox',{name:m['smt3.unlockCheck'],exact:true}).check()
  await defeat.getByRole('checkbox',{name:/Matador/}).check()
}
async function overflow(page:Page){
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true)
}
for(const [locale,m] of Object.entries(locales)){
  test('SMT III advanced '+locale+' conditional, evolution, Mitama, inheritance, cascade',async({page,context,baseURL})=>{
    test.setTimeout(90000)
    const errors:string[]=[];page.on('pageerror',e=>errors.push(String(e)))
    await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===new URL(baseURL!).origin?r.continue():r.abort())
    await context.addInitScript(l=>{localStorage.setItem('velvet-locale',l);localStorage.setItem('velvet-visit-warning-optout','1')},locale)
    await page.setViewportSize({width:390,height:844})
    await page.goto('/#/smt3/fusion/Matador')
    await button(page,m['smt3.advanced']).click()
    await choose(page,m['fusion.ingredient'].replace('{number}','1'),'Pixie')
    await choose(page,m['fusion.ingredient'].replace('{number}','2'),'Kodama')
    await matadorState(page,m)
    const fiendResponse=response(page,'fuse');await button(page,m['fusion.calculate']).click()
    const fiend=await ok(await fiendResponse);expect(fiend.result).toBe('Matador');expect(fiend.deathstones_used).toBe(1)
    await expect(status(page)).toContainText('Matador')
    await overflow(page)
    // Final recipe is carried into the explicit inheritance workbench.
    await status(page).getByRole('button',{name:m['smt3.inheritance'],exact:true}).click()
    await expect(page.getByRole('heading',{name:m['smt3.inheritance'],exact:true})).toBeVisible()
    await page.getByRole('checkbox',{name:'Dia',exact:true}).check()
    const inhResponse=response(page,'inheritance');await button(page,m['smt3.analyzeSkills']).click()
    const inh=await ok(await inhResponse);expect(inh.capacity.effective_slots).toBe(1);expect(inh.fusion.result).toBe('Matador')
    await expect(status(page)).toContainText(m['smt3.capacity'])
    const prepResponse=response(page,'plan-conditional-build');await button(page,m['smt3.prepareFinal']).click()
    const prep=await ok(await prepResponse);expect(prep.status).toBe('found');expect(prep.steps.at(-1).name).toBe('Matador')
    await expect(page.locator('.smt3-plan-steps .smt3-step')).toHaveCount(prep.steps.length)
    await overflow(page)
    await page.goto('/#/smt3/fusion/High%20Pixie')
    await button(page,m['smt3.evolution']).click()
    await choose(page,m['smt3.origin'],'Pixie')
    await page.getByLabel(m['smt3.currentLevel'],{exact:true}).fill('6')
    await page.getByLabel(m['smt3.protagonist'],{exact:true}).fill('6')
    await choose(page,m['smt3.confirmedLevelUp'],'yes')
    const evoResponse=response(page,'evolve');await button(page,m['smt3.evolveButton']).click()
    const evo=await ok(await evoResponse);expect(evo.result).toBe('High Pixie');expect(evo.status).toBe('eligible')
    await overflow(page)
    await button(page,m['smt3.enhancement']).click()
    await choose(page,m['smt3.demon'],'Phantom')
    await choose(page,m['smt3.historyMode'],'natural')
    const mitamaResponse=response(page,'enhance');await button(page,m['smt3.calculateEnhance']).click()
    const mitama=await ok(await mitamaResponse);expect(mitama.result).toBe('Phantom');expect(mitama.after.length).toBe(5)
    expect(mitama.stat_changes.length).toBe(2)
    await expect(page.locator('.smt3-stat-results>div')).toHaveCount(5)
    await overflow(page)
    await page.goto('/#/smt3/tree/Matador')
    await button(page,m['smt3.advancedTree']).click()
    await page.getByLabel(m['smt3.stones'],{exact:true}).fill('1')
    await matadorState(page,m,true)
    const branchResponse=response(page,'recipes');await button(page,m['smt3.optimizeState']).click()
    const recipe=await ok(await branchResponse);expect(recipe.recipes[0].result).toBe('Matador')
    await expect(page.locator('[data-smt3-used-stones]')).toHaveAttribute('data-smt3-used-stones','1')
    await expect(page.locator('[data-advanced-node]')).toHaveCount(3)
    await page.getByLabel(m['smt3.stones'],{exact:true}).fill('0')
    await expect(page.getByText(m['smt3.budgetExceeded'],{exact:true})).toBeVisible()
    await overflow(page)
    await page.setViewportSize({width:1440,height:900});await overflow(page)
    expect(errors).toEqual([])
  })
}
