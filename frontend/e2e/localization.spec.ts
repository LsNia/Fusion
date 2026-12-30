import { expect,test,type Page,type BrowserContext } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { en,type MessageKey,type Messages } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ja } from '../src/i18n/ja'
import { ko } from '../src/i18n/ko'

type Locale = 'en' | 'ru' | 'ja' | 'ko'
type Entity = {name:string;name_ja?:string;level:number;arcana:string}
const dictionaries: Record<Locale,Messages> = {en,ru,ja,ko}
const native:Record<Locale,string>={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const localeKeys:Locale[]=['en','ru','ja','ko']
const render=(locale:Locale,key:MessageKey,values:Record<string,string|number>={})=>
  dictionaries[locale][key].replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g,(_,name)=>String(values[name]??'{'+name+'}'))
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const label=(page:Page,l:Locale,key:MessageKey)=>button(page,render(l,key))
const nav=(page:Page,l:Locale,key:MessageKey)=>page.getByRole('navigation',{name:render(l,'nav.main')})
  .getByRole('button',{name:render(l,key),exact:true})
const display=(l:Locale,e:Entity)=>l==='ja'&&e.name_ja?e.name_ja:e.name
// Accessible labels retain canonical names next to verified Japanese aliases.
const displayLabel=(l:Locale,e:Entity)=>display(l,e)===e.name?e.name:display(l,e)+' ('+e.name+')'
const originOnly=async(context:BrowserContext,baseURL:string)=>context.route(/^https?:\/\//,route=>
  new URL(route.request().url()).origin===new URL(baseURL).origin?route.continue():route.abort())

test.beforeEach(async({context,baseURL})=>originOnly(context,baseURL!))

async function changeLocale(page:Page,from:Locale,to:Locale) {
  await page.locator('header.masthead').getByRole('button',{name:render(from,'common.language'),exact:true}).click()
  const modal=page.getByRole('dialog',{name:render(from,'common.languageChoose')})
  await expect(modal).toBeVisible()
  const choice=(code:Locale)=>modal.getByRole('button',{name:new RegExp('^'+native[code]+'(?:\\s+'+code.toUpperCase()+')?$')})
  for(const code of localeKeys)await expect(choice(code)).toBeVisible()
  await expect(choice(from)).toHaveAttribute('aria-pressed','true')
  await choice(to).click()
  await expect(page.locator('html')).toHaveAttribute('lang',to)
  await expect(page.locator('header.masthead').getByRole('button',{name:render(to,'common.language'),exact:true})).toBeVisible()
  await expect(modal).toHaveCount(0)
}

async function start(page:Page) {
  await page.goto('/#/p5r/compendium')
  await expect(page.locator('html')).toHaveAttribute('lang','en')
  await expect(page.getByRole('heading',{name:en['catalog.indexHeading']})).toBeVisible()
}

test('all four dictionaries have identical keys and preserve every interpolation placeholder',()=>{
  const keys=Object.keys(en).sort()
  expect(keys.length).toBeGreaterThan(200)
  const placeholders=(value:string)=>[...value.matchAll(/\{([A-Za-z][A-Za-z0-9_]*)\}/g)].map(m=>m[1]).sort()
  for(const locale of localeKeys) {
    const dictionary=dictionaries[locale]
    expect(Object.keys(dictionary).sort(),locale).toEqual(keys)
    for(const key of keys as MessageKey[]) {
      expect(typeof dictionary[key],locale+': '+key).toBe('string')
      expect(dictionary[key].trim(),locale+': '+key).not.toBe('')
      expect(placeholders(dictionary[key]),locale+': '+key).toEqual(placeholders(en[key]))
    }
    if(locale!=='en')for(const key of [
      'nav.tree','nav.collection','catalog.search','account.signIn','tree.optimize','tree.levelReasonOne','error.badCredentials'
    ] as MessageKey[])expect(dictionary[key],locale+': '+key).not.toBe(en[key])
  }
})

test('guest language changes to all four autonyms and survives reload independently',async({page})=>{
  await start(page)
  let current:Locale='en'
  // Returning to English is tested as an explicit user choice, not only default.
  for(const next of ['ru','ja','ko','en'] as Locale[]){
    await changeLocale(page,current,next)
    await expect(page.getByRole('heading',{name:render(next,'catalog.indexHeading')})).toBeVisible()
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('lang',next)
    await expect(page.getByRole('heading',{name:render(next,'catalog.indexHeading')})).toBeVisible()
    expect(await page.evaluate(()=>localStorage.getItem('velvet-locale'))).toBe(next)
    current=next
  }
})

for(const locale of ['ru','ja','ko'] as Locale[]) {
  test(`${locale}: translated routes, real canonical fusion, dynamic progression/error and mobile labels`,async({page},info)=>{
    await start(page)
    await changeLocale(page,'en',locale)
    const m=dictionaries[locale]
    for(const key of ['nav.compendium','nav.fusion','nav.tree','nav.build','nav.collection'] as MessageKey[])
      await expect(nav(page,locale,key)).toBeVisible()
    await expect(page.getByRole('heading',{name:m['catalog.indexHeading']})).toBeVisible()
    await expect.poll(()=>page.title()).toContain(m['nav.compendium'])
    const {entities}:{entities:Entity[]}=await (await page.request.get('/api/games/p5r/catalog')).json()
    const byName=new Map(entities.map(e=>[e.name,e]))
    const alice=byName.get('Alice')!
    const search=page.getByRole('searchbox',{name:m['catalog.search']})
    await expect(search).toHaveAttribute('placeholder',m['catalog.searchPlaceholder'])
    await search.fill('Alice') // canonical English search remains valid in every locale
    await expect(page.locator('.persona-row .view')).toHaveCount(1)
    await page.locator('.persona-row .view').click()
    await expect(page).toHaveURL(/#\/p5r\/compendium\/Alice$/)
    await expect(page.locator('.dossier h1')).toHaveText(display(locale,alice))
    if(locale==='ja'){
      await search.fill(alice.name_ja!)
      await expect(page.locator('.persona-row .view')).toHaveCount(1)
      await expect(page.locator('.persona-row .view')).toContainText(alice.name_ja!)
    }
    await expect(page.locator('.dossier')).toContainText(m['catalog.baseStats'])
    await expect(page.locator('.poster-meta')).toContainText(render(locale,('arcana.'+alice.arcana) as MessageKey))
    await expect(page.locator('.dossier')).toContainText('Die For Me!')
    await expect(page.locator('.dossier')).toContainText(m['common.sourceFallback'])
    if(locale==='ja')await expect(page.locator('.dossier .japanese')).toHaveText('Alice')
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-desktop-catalog.png')})

    // Display locale never changes the real canonical API recipe payload.
    await nav(page,locale,'nav.fusion').click()
    await expect(page.getByRole('heading',{name:m['fusion.calculator']})).toBeVisible()
    await expect(page.getByRole('combobox',{name:m['fusion.recipeTarget']})).toHaveValue('Alice')
    const recipeButton=page.locator('.recipe-list button').first()
    await recipeButton.click()
    const first=page.getByRole('combobox',{name:render(locale,'fusion.ingredient',{number:1})})
    const second=page.getByRole('combobox',{name:render(locale,'fusion.ingredient',{number:2})})
    expect([await first.inputValue(),await second.inputValue()].sort()).toEqual(['Belial','Nebiros'])
    const fusionResponse=page.waitForResponse(r=>r.url().endsWith('/api/games/p5r/fuse')&&r.request().method()==='POST')
    await label(page,locale,'fusion.calculate').click()
    const fusion=await fusionResponse
    expect(fusion.status()).toBe(200)
    expect(fusion.request().postDataJSON().ingredients.sort()).toEqual(['Belial','Nebiros'])
    expect(await fusion.json()).toMatchObject({result:'Alice'})
    await expect(page.locator('.outcome')).toContainText(display(locale,alice))
    await expect(page.getByRole('heading',{name:render(locale,'fusion.resultHeading',{kind:m['recipe.special']})})).toBeVisible()

    await label(page,locale,'fusion.openTree').click()
    await expect(page.getByRole('heading',{name:m['catalog.fusionTree']})).toBeVisible()
    const policy=page.getByRole('combobox',{name:m['tree.recipePolicy']})
    await expect(policy).toHaveValue('progression')
    await expect(policy.locator('option[value="classic"]')).toHaveText(m['tree.classic'])
    const target=page.getByRole('combobox',{name:m['tree.targetPersona']})
    await expect(target).toHaveValue('Alice')
    await target.selectOption('Alilat')
    const inspector=page.getByRole('complementary',{name:m['tree.routeDetails']})
    await expect(inspector.getByRole('heading',{name:display(locale,byName.get('Alilat')!)})).toBeVisible()
    const high=inspector.locator('.vc-recipes button').filter({hasText:display(locale,byName.get('Ariadne Picaro')!)}).filter({hasText:display(locale,byName.get('Ardha')!)})
    await expect(high).toBeDisabled()
    // A real dynamic level message must retain both base levels and the exact localized template.
    const expected=render(locale,'tree.levelReasonOne',{
      names:render(locale,'tree.namedLevel',{name:displayLabel(locale,byName.get('Ardha')!),level:84}),
      target:displayLabel(locale,byName.get('Alilat')!),level:81
    })
    await expect(high).toContainText(expected)
    await expect(high).toContainText('84')
    await expect(high).toContainText('81')
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-desktop-tree.png')})
    const phone=await page.context().newPage()
    try {
      await phone.setViewportSize({width:390,height:844})
      await phone.goto('/#/p5r/tree/Alilat')
      await expect(phone.locator('html')).toHaveAttribute('lang',locale)
      await expect(phone.getByRole('combobox',{name:m['tree.recipePolicy']})).toHaveValue('progression')
      expect(await phone.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
      await expect.poll(()=>phone.evaluate(()=>{
        const canvas=document.querySelector('.vc-canvas')?.getBoundingClientRect()
        const root=document.querySelector('.react-flow__node[data-id="r"]')?.getBoundingClientRect()
        return !!canvas&&!!root&&root.left>=canvas.left-4&&root.right<=canvas.right+4&&root.top>=canvas.top-4&&root.bottom<=canvas.bottom+4
      })).toBe(true)
      if(process.env.FUSION_CAPTURE)await phone.screenshot({path:info.outputPath(locale+'-mobile-tree.png'),fullPage:true})
    } finally {await phone.close()}
    await target.selectOption('Trumpeter')
    await expect(inspector.getByText(m['tree.noLowerBranch'])).toBeVisible()
    const noRoute=page.waitForResponse(r=>r.url().endsWith('/api/games/p5r/optimize')&&r.request().method()==='POST')
    await label(page,locale,'tree.optimize').click()
    expect((await noRoute).status()).toBe(422)
    await expect(inspector.getByText(m['error.noLowerRoute'],{exact:false})).toBeVisible()
    await expect(policy).toHaveValue('progression')

    // Deliberately opt into the classic policy to reproduce a real ancestor
    // cycle in each localized UI; names and backend identity stay unchanged.
    await target.selectOption('Maria')
    await policy.selectOption('classic')
    const mariaPair=inspector.locator('.vc-recipes button').filter({hasText:display(locale,byName.get('Baal')!)}).filter({hasText:display(locale,byName.get('Futsunushi')!)})
    await expect(mariaPair).toBeEnabled()
    await mariaPair.click()
    await button(page,render(locale,'tree.expand',{name:displayLabel(locale,byName.get('Futsunushi')!)})).click()
    await button(page,render(locale,'tree.expand',{name:displayLabel(locale,byName.get('Cybele')!)})).click()
    const circular=inspector.locator('.vc-recipes button').filter({hasText:display(locale,byName.get('King Frost')!)}).filter({hasText:display(locale,byName.get('Maria')!)})
    await expect(circular).toBeDisabled()
    await expect(circular).toContainText(render(locale,'tree.circularReason',{names:displayLabel(locale,byName.get('Maria')!)}))

    await nav(page,locale,'nav.build').click()
    await expect(page.getByRole('heading',{name:m['build.planner']})).toBeVisible()
    await expect(page.getByLabel(m['build.name'])).toBeVisible()
    await expect(page.getByRole('heading',{name:m['build.availableSkills']})).toBeVisible()
    const skillSearch=page.getByRole('searchbox',{name:m['build.searchSkills']})
    await expect(skillSearch).toHaveAttribute('placeholder',m['build.searchPlaceholder'])
    await nav(page,locale,'nav.collection').click()
    await expect(page.getByRole('heading',{name:m['nav.collection'],exact:true})).toBeVisible()
    await expect(page.getByRole('progressbar',{name:m['catalog.progress']})).toBeVisible()
    await expect(page.getByText(render(locale,'common.countOwned',{owned:0,total:entities.length}))).toBeVisible()

    // Mobile layout: actual labels and CJK/Cyrillic text, not English placeholders.
    await page.setViewportSize({width:390,height:844})
    await expect(nav(page,locale,'nav.collection')).toBeVisible()
    expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
    if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath(locale+'-mobile-collection.png'),fullPage:true})
    await page.setViewportSize({width:1440,height:900})

    await label(page,locale,'library.pinnedItems').click()
    const library=page.getByRole('dialog',{name:m['library.title']})
    for(const key of ['library.pinned','library.plansBuilds','library.favorites'] as MessageKey[])
      await expect(library.getByRole('button',{name:m[key],exact:true})).toBeVisible()
    await expect(library.getByText(m['library.guestPrompt'],{exact:true})).toBeVisible()
    await library.getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
    await label(page,locale,'nav.chooseGame').click()
    const chooser=page.getByRole('dialog',{name:m['nav.chooseGame']})
    await expect(chooser.getByRole('button',{name:'Persona 5 '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 3 Reload '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 3 '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 4 Golden '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 4 '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 3 FES '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 3 Portable '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 2: Innocent Sin '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 2: Eternal Punishment '+m['common.available'],exact:true})).toBeVisible()
    await expect(chooser.getByRole('button',{name:'Persona 5 Strikers '+m['common.available'],exact:true})).toBeVisible()
    await chooser.getByRole('button',{name:'Shin Megami Tensei III: Nocturne '+m['nav.awaitingData'],exact:true}).click()
    await expect(page.getByText(m['nav.unavailableEdition'],{exact:true})).toBeVisible()
    await page.locator('header.masthead').getByRole('button',{name:m['nav.chooseGame'],exact:true}).click()
    await chooser.getByRole('button',{name:'Persona 5 Royal '+m['common.available'],exact:true}).click()
    await expect(page.getByRole('heading',{name:m['catalog.indexHeading']})).toBeVisible()

    await label(page,locale,'account.preferences').click()
    const prefs=page.getByRole('dialog')
    await expect(prefs.getByRole('combobox',{name:m['common.language']})).toHaveValue(locale)
    await expect(prefs.getByLabel(m['account.velvetTheme'])).toBeVisible()
    await expect(prefs.getByLabel(m['account.interfaceSounds'])).toBeVisible()
    await expect(prefs.getByRole('button',{name:m['account.savePreferences'],exact:true})).toBeVisible()
    await prefs.getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
    await label(page,locale,'account.signIn').click()
    const dialog=page.getByRole('dialog')
    await expect(dialog.getByLabel(m['account.email'])).toBeVisible()
    await expect(dialog.getByLabel(m['account.password'])).toBeVisible()
    await dialog.getByLabel(m['account.email']).fill(randomUUID()+'@example.com')
    await dialog.getByLabel(m['account.password']).fill('Test-only-nonexistent')
    const rejected=page.waitForResponse(r=>r.url().endsWith('/api/auth/login')&&r.request().method()==='POST')
    await dialog.locator('button.primary').click()
    expect((await rejected).status()).toBe(401)
    await expect(dialog.getByText(m['error.badCredentials'],{exact:true})).toBeVisible()
    // Synthetic validation data must never leak into an error bubble. The
    // real 401 above proves a known detail is translated; an unknown detail
    // (including arrays) must instead use a localized safe fallback.
    await page.route('**/api/auth/login',route=>route.fulfill({
      status:503,json:{detail:[{input:'qa-private-marker-not-a-real-secret',msg:'Unknown server detail'}]}
    }))
    await dialog.locator('button.primary').click()
    await expect(dialog.getByText(m['error.serverUnavailable'],{exact:true})).toBeVisible()
    await expect(dialog.getByText(/qa-private-marker-not-a-real-secret|Unknown server detail/)).toHaveCount(0)
  })
}

async function signIn(page:Page,locale:Locale,name:string,email:string,password:string,after:Locale) {
  const m=dictionaries[locale]
  await label(page,locale,'account.signIn').click()
  const modal=page.getByRole('dialog')
  if(name){
    await modal.getByRole('button',{name:m['account.createAccount'],exact:true}).click()
    await modal.getByLabel(m['account.displayName']).fill(name)
  }
  await modal.getByLabel(m['account.email']).fill(email)
  await modal.getByLabel(m['account.password']).fill(password)
  const endpoint=name?'/api/auth/register':'/api/auth/login'
  async function submit(){
    const pending=page.waitForResponse(r=>r.url().endsWith(endpoint)&&r.request().method()==='POST')
    await modal.locator('button.primary').click()
    return pending
  }
  let response=await submit()
  if(name&&response.status()===429){
    // Full suites share one loopback peer and the real limiter remains on.
    // Respect the actual Retry-After once; never bypass authentication limits.
    const seconds=Number(response.headers()['retry-after'])
    expect(seconds).toBeGreaterThan(0)
    expect(seconds).toBeLessThanOrEqual(60)
    await page.waitForTimeout((seconds+1)*1000)
    response=await submit()
  }
  expect(response.status()).toBe(name?201:200)
  await expect(page.locator('html')).toHaveAttribute('lang',after)
  await expect(label(page,after,'account.profile')).toBeVisible()
}
async function signOut(page:Page,current:Locale,guest:Locale) {
  await label(page,current,'account.profile').click()
  await label(page,current,'account.signOut').click()
  await expect(page.locator('html')).toHaveAttribute('lang',guest)
  await expect(label(page,guest,'account.signIn')).toBeVisible()
}

test('signed-in locale survives reload and account switches never change guest locale',async({page})=>{
  test.setTimeout(120_000)
  await start(page)
  await changeLocale(page,'en','ko')
  await changeLocale(page,'ko','en')
  const id=randomUUID()
  const a='locale-a-'+id+'@example.com',b='locale-b-'+id+'@example.com'
  const password='Test-only-'+id
  await signIn(page,'en','Account A',a,password,'en')
  const peer=await page.context().newPage()
  await peer.goto('/#/p5r/compendium')
  await expect(label(peer,'en','account.profile')).toHaveText('Account A')
  await changeLocale(page,'en','ru')
  await expect(peer.locator('html')).toHaveAttribute('lang','ru')
  await expect(label(peer,'ru','account.profile')).toHaveText('Account A')
  let profile=await (await page.request.get('/api/me')).json()
  expect(profile.preferences.locale).toBe('ru')
  expect(await page.evaluate(()=>localStorage.getItem('velvet-locale'))).toBe('en')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang','ru')
  await expect(label(page,'ru','account.profile')).toHaveText('Account A')
  await signOut(page,'ru','en')
  await expect(peer.locator('html')).toHaveAttribute('lang','en')
  await expect(label(peer,'en','account.signIn')).toBeVisible()
  await signIn(page,'en','Account B',b,password,'en')
  await expect(label(peer,'en','account.profile')).toHaveText('Account B')
  profile=await (await page.request.get('/api/me')).json()
  expect(profile.preferences).not.toHaveProperty('locale','ru')
  // Account B deliberately uses the profile form rather than the header
  // dialog, so both locale preference controls are covered.
  await label(page,'en','account.profile').click()
  const profileDialog=page.getByRole('dialog',{name:en['account.profile']})
  await profileDialog.getByRole('combobox',{name:en['common.language']}).selectOption('ja')
  await profileDialog.getByRole('button',{name:en['account.savePreferences'],exact:true}).click()
  await expect(page.locator('html')).toHaveAttribute('lang','ja')
  await expect(profileDialog).toHaveCount(0)
  await expect(peer.locator('html')).toHaveAttribute('lang','ja')
  await expect(label(peer,'ja','account.profile')).toHaveText('Account B')
  await peer.close()
  profile=await (await page.request.get('/api/me')).json()
  expect(profile.preferences.locale).toBe('ja')
  expect(await page.evaluate(()=>localStorage.getItem('velvet-locale'))).toBe('en')
  await signOut(page,'ja','en')
  await signIn(page,'en','',a,password,'ru')
  profile=await (await page.request.get('/api/me')).json()
  expect(profile.preferences.locale).toBe('ru')
  await signOut(page,'ru','en')
  await signIn(page,'en','',b,password,'ja')
  profile=await (await page.request.get('/api/me')).json()
  expect(profile.preferences.locale).toBe('ja')
  expect(await page.evaluate(()=>localStorage.getItem('velvet-locale'))).toBe('en')
})


