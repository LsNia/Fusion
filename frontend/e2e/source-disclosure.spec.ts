import { expect,test,type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { en } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'

type Source = {id:string;status:string;notes:string;conflicts:string;url:string;imported:string}
type Entity = {name:string;source_id:string;name_ja_source_id?:string}
type Catalog = {entities:Entity[];skills:{name:string;source_id:string}[];sources:Source[]}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
test.beforeEach(async({context,baseURL})=>{
  await context.route(/^https?:\/\//,route=>
    new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort())
})

test('edition source caveat is available across routes and prioritizes actual Persona references',async({page},info)=>{
  await page.goto('/#/p5r/compendium/Maria')
  const original:Catalog=await (await page.request.get('/api/games/p5r/catalog')).json()
  const maria=original.entities.find(e=>e.name==='Maria')!
  const conflict=original.sources.find(s=>s.id===maria.source_id)!
  expect(conflict.status).toBe('Conflicting')
  expect(maria.name_ja_source_id).toBeTruthy()
  for(const path of ['compendium/Maria','fusion/Alice','tree/Maria','collection']){
    await page.goto('/#/p5r/'+path)
    await expect(page.getByText(en['source.coverageNotice'],{exact:true})).toBeVisible()
    await button(page,en['catalog.dataSources']).click()
    const sources=page.getByRole('dialog',{name:en['catalog.dataSources']})
    await expect(sources.getByText(en['source.coverageDetail'],{exact:true})).toBeVisible()
    await expect(sources.locator('.source')).toHaveCount(original.sources.length)
    const raw=sources.locator('.source').filter({has:page.getByRole('link',{name:conflict.id,exact:true})})
    await expect(raw.getByText(en['source.Conflicting'],{exact:false})).toBeVisible()
    await expect(raw.getByText(conflict.notes,{exact:true})).toBeVisible()
    if(conflict.conflicts)await expect(raw.getByText(conflict.conflicts,{exact:true})).toBeVisible()
    await sources.getByRole('button',{name:en['common.closeDialog'],exact:true}).click()
  }
  await page.goto('/#/p5r/compendium/Maria')
  await button(page,en['common.language']).click()
  await page.getByRole('dialog',{name:en['common.languageChoose']}).getByRole('button',{name:/^Русский(?:\s+RU)?$/}).click()
  await expect(page.locator('html')).toHaveAttribute('lang','ru')
  await expect(page.getByText(ru['source.coverageNotice'],{exact:true})).toBeVisible()
  await button(page,ru['source.recordSources']+' · '+ru['source.Conflicting']).click()
  const relevant=page.getByRole('dialog',{name:ru['catalog.dataSources']})
  await expect(relevant.getByText(ru['source.relevant'],{exact:true})).toBeVisible()
  const cards=relevant.locator('.source')
  await expect(cards).toHaveCount(original.sources.length)
  const ids = original.sources.filter(s=>s.id===maria.source_id||s.id===maria.name_ja_source_id).map(s=>s.id)
  expect(ids).toHaveLength(2)
  for(const [index,id] of ids.entries())await expect(cards.nth(index).getByRole('link',{name:id,exact:true})).toBeVisible()
  const primary=cards.filter({has:page.getByRole('link',{name:maria.source_id,exact:true})})
  await expect(primary).toContainText(ru['source.Conflicting'])
  await expect(primary.getByText(conflict.notes,{exact:true})).toBeVisible()
  if(conflict.conflicts)await expect(primary.getByText(conflict.conflicts,{exact:true})).toBeVisible()
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('royal-maria-relevant-sources-ru.png')})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1)
  await expect.poll(()=>relevant.evaluate(modal=>{
    const rect=modal.getBoundingClientRect()
    return rect.left>=-1&&rect.right<=innerWidth+1&&rect.top>=-1&&rect.bottom<=innerHeight+1
  })).toBe(true)
  if(process.env.FUSION_CAPTURE)await page.screenshot({path:info.outputPath('royal-maria-mobile-relevant-sources-ru.png')})
  await page.setViewportSize({width:1440,height:900})
  await relevant.getByRole('button',{name:ru['common.closeDialog'],exact:true}).click()
  await page.goto('/#/p5r/compendium/Alice')
  const skill=original.skills.find(s=>s.name==='Die For Me!')!
  const skillReference=original.sources.find(s=>s.id===skill.source_id)!
  await page.getByRole('button',{name:/Die For Me!/}).click()
  const skillModal=page.getByRole('dialog',{name:'Die For Me!'})
  await expect(skillModal.getByRole('heading',{name:ru['source.skillSource']})).toBeVisible()
  await expect(skillModal.locator('.source')).toHaveCount(1)
  await expect(skillModal.getByRole('link',{name:skillReference.id,exact:true})).toBeVisible()
  await expect(skillModal.getByText(skillReference.notes,{exact:true})).toBeVisible()
  // UI presentation and locale changes do not rewrite any catalogue field.
  expect(await (await page.request.get('/api/games/p5r/catalog')).json()).toEqual(original)
})

test('profile save omits an untouched unavailable game preference while real other settings commit',async({page})=>{
  await page.goto('/#/p5r/compendium')
  await button(page,'Sign in').click()
  const auth=page.getByRole('dialog')
  await auth.getByRole('button',{name:'Create account',exact:true}).click()
  const id=randomUUID()
  await auth.getByLabel('Display name').fill('Rollback preference test')
  await auth.getByLabel('Email').fill(id+'@example.com')
  await auth.getByLabel('Password').fill('Test-only-'+id)
  const registration=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST')
  await auth.locator('button.primary').click()
  expect((await registration).status()).toBe(201)
  await expect(button(page,'Profile')).toHaveText('Rollback preference test')
  const actualProfile=await (await page.request.get('/api/me')).json()
  expect(actualProfile.preferences.game).toBe('p5r')
  const games=await (await page.request.get('/api/games')).json()
  expect(games.find((g:{id:string})=>g.id==='smt5').available).toBe(false)
  const patches:unknown[]=[]
  // Simulate only a stale legacy profile representation. The write below
  // goes to the real disposable backend and no unavailable game is persisted.
  await page.route('**/api/me',async route=>{
    if(route.request().method()==='GET'){
      const response=await route.fetch()
      const user=await response.json()
      return route.fulfill({response,json:{...user,preferences:{...user.preferences,game:'smt5'}}})
    }
    if(route.request().method()==='PATCH'){
      patches.push(route.request().postDataJSON())
    }
    return route.fallback()
  })
  await page.reload()
  await expect(button(page,'Profile')).toHaveText('Rollback preference test')
  await button(page,'Profile').click()
  const profile=page.getByRole('dialog',{name:'Profile'})
  await profile.getByLabel('Interface sounds').check()
  const saving=page.waitForResponse(r=>r.url().endsWith('/api/me')&&r.request().method()==='PATCH')
  await profile.getByRole('button',{name:'Save preferences',exact:true}).click()
  const saved=await saving
  expect(saved.status()).toBe(200)
  expect(patches).toHaveLength(1)
  expect(patches[0]).toMatchObject({preferences:{sound:true}})
  expect((patches[0] as {preferences:Record<string,unknown>}).preferences).not.toHaveProperty('game')
  await expect(profile).toHaveCount(0)
  const after=await (await page.request.get('/api/me')).json()
  expect(after.preferences).toMatchObject({game:actualProfile.preferences.game,sound:true})
})
