import {expect,test,type Page} from '@playwright/test'
import {en} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

test.skip(process.env.FUSION_TEST_SMT3 !== '1', 'Run with explicitly authorized local SMT III snapshot.')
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
for(const [locale,m] of Object.entries(locales)){
  test('SMT III '+locale+' catalogue, direct fusion, progression and narrow layout',async({page,context,baseURL})=>{
    const errors:string[]=[]
    page.on('pageerror',e=>errors.push(String(e)))
    await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===new URL(baseURL!).origin?r.continue():r.abort())
    await context.addInitScript((l)=>{localStorage.setItem('velvet-locale',l);localStorage.setItem('velvet-visit-warning-optout','1')},locale)
    await page.setViewportSize({width:390,height:844})
    await page.goto('/#/smt3/compendium/Pixie')
    await expect(page.locator('.poster h1')).toHaveText(locale==='ja'?"\u30d4\u30af\u30b7\u30fc":'Pixie')
    await expect(page.locator('.source-disclosure')).toContainText(m['smt3.advancedScope'])
    await expect(page.locator('.poster-meta')).toContainText(m['arcana.Fairy'])
    await expect(page.locator('.stats')).toContainText('HP 36')
    await expect(page.locator('.stats')).toContainText('MP 24')
    await expect(page.locator('.affinities .match')).toHaveCount(10)
    await expect(page.getByRole('navigation').getByRole('button',{name:m['nav.build'],exact:true})).toBeVisible()
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true)
    await page.goto('/#/smt3/fusion/Isora')
    await choose(page,m['fusion.ingredient'].replace('{number}','1'),'Pixie')
    await choose(page,m['fusion.ingredient'].replace('{number}','2'),'Sudama')
    await page.getByRole('button',{name:m['fusion.calculate'],exact:true}).click()
    await expect(page.locator('.outcome')).toContainText('Isora')
    await page.goto('/#/smt3/tree/Shiva')
    await expect(page.locator('.vc-tree')).toBeVisible()
    await page.getByRole('button',{name:m['tree.optimize'],exact:true}).click()
    await expect(page.locator('.vc-tree .react-flow__node')).toHaveCount(3)
    await expect(page.locator('.vc-tree .vc-node.loop')).toHaveCount(0)
    await page.goto('/#/smt3/build/Pixie')
    await expect(page.getByRole('heading',{name:m['smt3.inheritance'],exact:true})).toBeVisible()
    await page.setViewportSize({width:1440,height:900})
    await page.goto('/#/smt3/compendium/Beelzebub%20F')
    await expect(page.locator('.poster h1')).toHaveText(locale==='ja'?"\u30d9\u30eb\u30bc\u30d6\u30d6(\u877f)":'Beelzebub F')
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true)
    expect(errors).toEqual([])
  })
}
