import { expect,test,type Page } from '@playwright/test'
import { en } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'

const legacy=['Phys','Gun','Fire','Ice','Elec','Wind','Psy','Nuke','Bless','Curse']
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const grid=(page:Page)=>page.locator('.affinities .match')
test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>
  new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))

test('legacy P5 and Royal use their exact affinity order and correct real filter positions',async({page})=>{
  for(const edition of ['p5r','p5']){
    const response=await page.request.get('/api/games/'+edition+'/catalog')
    expect(response.status()).toBe(200)
    const catalog=await response.json()
    expect(catalog.metadata).toBeUndefined()
    const entity=catalog.entities.find((e:{name:string})=>e.name==='Orpheus')
    expect(entity.level).toBe(26)
    expect(entity.elems).toEqual(['-','-','-','-','wk','-','-','-','rs','wk'])
    await page.goto('/#/'+edition+'/compendium/Orpheus')
    await expect(page.locator('.dossier h1')).toHaveText('Orpheus')
    await expect(grid(page).locator('dt')).toHaveText(legacy)
    expect(await grid(page).evaluateAll(rows=>rows.map(row=>row.getAttribute('data-element')))).toEqual(legacy)
    await expect(grid(page).filter({has:page.locator('dt',{hasText:'Elec'})}).locator('dd')).toHaveText('Weak')
    await expect(grid(page).filter({has:page.locator('dt',{hasText:'Bless'})}).locator('dd')).toHaveText('Resist')
    await expect(grid(page).filter({has:page.locator('dt',{hasText:'Curse'})}).locator('dd')).toHaveText('Weak')
    const trait=page.locator('.trait-strip').getByText('Trait',{exact:true})
    if(edition==='p5r')await expect(trait).toBeVisible()
    else await expect(trait).toHaveCount(0)

    await page.getByRole('searchbox',{name:'Search Personas'}).fill('Orpheus')
    await button(page,'More filters').click()
    await expect(page.getByRole('combobox',{name:'Collection status or type'}).locator('option[value="treasure"]')).toHaveText('Treasure Demons')
    const resist=page.getByRole('combobox',{name:'Resistance or better'})
    const weak=page.getByRole('combobox',{name:'Weakness',exact:true})
    await resist.selectOption('Bless')
    await expect(button(page,'View Orpheus')).toBeVisible()
    await resist.selectOption('Ice')
    await expect(button(page,'View Orpheus')).toHaveCount(0)
    await resist.selectOption('')
    await weak.selectOption('Elec')
    await expect(button(page,'View Orpheus')).toBeVisible()
    await weak.selectOption('Wind')
    await expect(button(page,'View Orpheus')).toHaveCount(0)

    await page.goto('/#/'+edition+'/build/Orpheus')
    await expect(grid(page).locator('dt')).toHaveText(legacy)
    expect(await grid(page).evaluateAll(rows=>rows.map(row=>row.getAttribute('data-element')))).toEqual(legacy)
    await expect(grid(page).filter({has:page.locator('dt',{hasText:'Elec'})}).locator('dd')).toHaveText('Weak')
    await expect(page.getByText(en['build.inheritanceScope'],{exact:true})).toBeVisible()
  }
})

// Deliberately corrupt a copy of the real published response in the browser
// only. The actual catalogue/API must remain valid; both missing metadata
// and one structurally invalid field must fail closed instead of displaying P5.
for(const defect of ['missing','duplicate'] as const){
  test(`Reload rejects ${defect} edition metadata instead of using P5 labels`,async({page})=>{
    const realGames=await(await page.request.get('/api/games')).json()
    expect(realGames.find((edition:{id:string})=>edition.id==='p3r').available).toBe(true)
    const real=await page.request.get('/api/games/p3r/catalog')
    expect(real.status()).toBe(200)
    const original=await real.json()
    const fake=JSON.parse(JSON.stringify(original))
    if(defect==='missing') delete fake.metadata
    else fake.metadata.affinity_elements[1]=fake.metadata.affinity_elements[0]
    await page.route('**/api/games/p3r/catalog',route=>route.fulfill({json:fake}))
    await page.goto('/#/p3r/compendium')
    await expect(page.getByText(en['error.editionMetadata'],{exact:true})).toBeVisible()
    await expect(page.getByRole('heading',{name:en['catalog.indexHeading']})).toHaveCount(0)
    await expect(page.locator('.dossier')).toHaveCount(0)
    await expect(grid(page)).toHaveCount(0)
    await button(page,en['common.language']).click()
    await page.getByRole('dialog',{name:en['common.languageChoose']}).getByRole('button',{name:/^Русский(?:\s+RU)?$/}).click()
    await expect(page.locator('html')).toHaveAttribute('lang','ru')
    await expect(page.getByText(ru['error.editionMetadata'],{exact:true})).toBeVisible()
    await expect(grid(page)).toHaveCount(0)
    // Browser routing cannot modify the genuine edition snapshot.
    const stillReal=await page.request.get('/api/games/p3r/catalog')
    expect(stillReal.status()).toBe(200)
    expect(await stillReal.json()).toEqual(original)
  })
}
