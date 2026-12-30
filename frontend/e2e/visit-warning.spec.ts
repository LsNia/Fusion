import {expect,test,type Page,type BrowserContext} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {en,type Messages} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

// Unlike unrelated regressions which use an explicitly opted-out test profile,
// every test here starts with clean cookies and local/session storage.
// Let the real Edge attempt BFCache; the history test records whether it did.
test.use({storageState:{cookies:[],origins:[]},launchOptions:{ignoreDefaultArgs:['--disable-back-forward-cache']}})
const optOutKey='velvet-visit-warning-optout',stateKey='velvet-visit-warning-state'
type Locale='en'|'ru'|'ja'|'ko'
const dictionaries:Record<Locale,Messages>={en,ru,ja,ko}
const editions=['p1-ps1','p1-psp','p2-ep','p2-is','p3','p3-fes','p3p','p3r','p4','p4g','p5','p5r','p5s']
const warning=(page:Page)=>page.locator('dialog.visit-warning')
const msg=(page:Page,locale:Locale='en')=>page.getByRole('dialog',{name:dictionaries[locale]['visitWarning.title'],exact:true})
const check=(page:Page,locale:Locale='en')=>msg(page,locale).getByRole('checkbox',{name:dictionaries[locale]['visitWarning.optOut'],exact:true})
const ok=(page:Page,locale:Locale='en')=>msg(page,locale).getByRole('button',{name:dictionaries[locale]['visitWarning.ok'],exact:true})
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const entry=(visit:string,game='p5r',view='compendium')=>'/?qa-visit='+encodeURIComponent(visit)+'#/'+game+'/'+view
async function restrict(context:BrowserContext,baseURL:string){await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===new URL(baseURL).origin?r.continue():r.abort())}
test.beforeEach(async({context,baseURL})=>restrict(context,baseURL!))
async function visible(page:Page,locale:Locale='en'){
  const d=msg(page,locale);await expect(d).toBeVisible();await expect(warning(page)).toHaveCount(1);await expect(d.getByText(dictionaries[locale]['visitWarning.body'],{exact:true})).toBeVisible();await expect(check(page,locale)).not.toBeChecked();await expect(ok(page,locale)).toBeEnabled()
  expect(await warning(page).evaluate((el:HTMLDialogElement)=>({modal:el.matches(':modal'),desc:document.getElementById(el.getAttribute('aria-describedby')??'')?.textContent?.trim(),label:document.getElementById(el.getAttribute('aria-labelledby')??'')?.textContent?.trim()}))).toEqual({modal:true,desc:dictionaries[locale]['visitWarning.body'],label:dictionaries[locale]['visitWarning.title']})
}
async function close(page:Page,locale:Locale='en'){await ok(page,locale).click();await expect(warning(page)).toHaveCount(0)}
async function stored(page:Page){return page.evaluate(({optOutKey,stateKey})=>({optout:localStorage.getItem(optOutKey),visit:sessionStorage.getItem(stateKey)}),{optOutKey,stateKey})}
async function navType(page:Page){return page.evaluate(()=>((performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming|undefined)?.type??'unknown'))}
async function geometry(page:Page,locale:Locale,width:number){
  await page.setViewportSize({width,height:width===390?844:900});await page.evaluate(async()=>{await document.fonts.ready;await new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))})
  const g=await warning(page).evaluate((d:HTMLDialogElement)=>{const rect=d.getBoundingClientRect(),labels=[...d.querySelectorAll<HTMLElement>('h2,p,label,button')];return {rect:{left:rect.left,top:rect.top,right:rect.right,bottom:rect.bottom},width:innerWidth,height:innerHeight,documentWidth:document.documentElement.scrollWidth,client:d.clientWidth,scroll:d.scrollWidth,textClips:labels.filter(e=>e.clientWidth>0&&e.scrollWidth>e.clientWidth+3).map(e=>e.textContent?.trim()),splits:labels.flatMap(e=>{const out:string[]=[];const tree=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);let n:Node|null;while((n=tree.nextNode())){const text=n.textContent??'';for(const m of text.matchAll(/[\p{Script=Latin}\p{Script=Cyrillic}\p{M}]{3,}/gu)){const range=document.createRange();range.setStart(n,m.index!);range.setEnd(n,m.index!+m[0].length);const lines=new Set([...range.getClientRects()].filter(r=>r.width>0&&r.height>0).map(r=>Math.round(r.top)));if(lines.size>1)out.push(m[0])}}return out})}})
  const label=locale+' '+width;expect(g.rect.left,label).toBeGreaterThanOrEqual(-1);expect(g.rect.right,label).toBeLessThanOrEqual(g.width+1);expect(g.rect.top,label).toBeGreaterThanOrEqual(-1);expect(g.rect.bottom,label).toBeLessThanOrEqual(g.height+1);expect(g.documentWidth-g.width,label).toBeLessThanOrEqual(1);expect(g.scroll-g.client,label).toBeLessThanOrEqual(1);expect(g.textClips,label).toEqual([]);expect(g.splits,label).toEqual([]);await expect(ok(page,locale)).toBeVisible();await expect(check(page,locale)).toBeVisible()
}

test('new real site entry is a blocking accessible notice; unchecked OK dismisses this visit only, internal routes and reload stay clear',async({page})=>{
  await page.goto(entry('first'));expect(await navType(page)).toBe('navigate');await visible(page);await expect(ok(page)).toBeFocused();expect(await stored(page)).toEqual({optout:null,visit:'pending'})
  await page.keyboard.press('Tab');await expect(check(page)).toBeFocused();await page.keyboard.press('Tab');await expect(ok(page)).toBeFocused();await page.keyboard.press('Shift+Tab');await expect(check(page)).toBeFocused();await page.keyboard.press('Shift+Tab');await expect(ok(page)).toBeFocused()
  await page.keyboard.press('Escape');await expect(warning(page)).toBeVisible();await page.mouse.click(1,1);await expect(warning(page)).toBeVisible();await expect(warning(page).getByRole('button')).toHaveCount(1)
  const original=await page.evaluate(()=>location.hash);const background=await page.locator('header .nav-item').nth(1).boundingBox();expect(background).toBeTruthy();await page.mouse.click(background!.x+background!.width/2,background!.y+background!.height/2);expect(await page.evaluate(()=>location.hash)).toBe(original);await expect(warning(page)).toBeVisible()
  await check(page).check();expect((await stored(page)).optout).toBeNull();await check(page).uncheck();await close(page);expect(await stored(page)).toEqual({optout:null,visit:'dismissed'});await expect(page.getByRole('heading',{name:en['catalog.indexHeading']})).toBeVisible()
  await page.getByRole('navigation',{name:'Main'}).getByRole('button',{name:en['nav.fusion'],exact:true}).click();await expect(page).toHaveURL(/#\/p5r\/fusion/);await expect(warning(page)).toHaveCount(0)
  await page.goBack();await expect(page).toHaveURL(/#\/p5r\/compendium/);await expect(warning(page)).toHaveCount(0);await page.goForward();await expect(page).toHaveURL(/#\/p5r\/fusion/);await expect(warning(page)).toHaveCount(0)
  await page.reload();expect(await navType(page)).toBe('reload');await expect(page.getByRole('heading',{name:en['fusion.calculator']})).toBeVisible();await expect(warning(page)).toHaveCount(0);expect(await stored(page)).toEqual({optout:null,visit:'dismissed'})
})

test('reload of an unacknowledged warning retains that pending visit, resets unchecked selection, and does not commit opt-out',async({page})=>{
  await page.goto(entry('pending'));await visible(page);await check(page).check();expect((await stored(page)).optout).toBeNull();await page.reload();expect(await navType(page)).toBe('reload');await visible(page);expect(await stored(page)).toEqual({optout:null,visit:'pending'});await close(page);await page.reload();await expect(warning(page)).toHaveCount(0);expect(await stored(page)).toEqual({optout:null,visit:'dismissed'})
  await page.goto(entry('next-real-entry','p5s','fusion'));expect(await navType(page)).toBe('navigate');await visible(page);await close(page)
})

test('leaving the site then returning through browser Back/Forward or a new document is a fresh visit, not an internal route',async({page})=>{
  await page.addInitScript(()=>{(window as any).__qaPageshow=[];window.addEventListener('pageshow',e=>(window as any).__qaPageshow.push({persisted:e.persisted,type:(performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming|undefined)?.type}))})
  await page.goto(entry('history'));await visible(page);await close(page)
  // Deliberately leave the origin using a data document; no real external site/network request.
  const away='data:text/html,<title>Private QA away page</title><p>Not the Fusion site</p>'
  await page.goto(away);await expect(page).toHaveTitle('Private QA away page');await page.goBack({waitUntil:'commit'});await visible(page)
  const occurrence=await page.evaluate(()=>({type:(performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming|undefined)?.type,events:(window as any).__qaPageshow as {persisted:boolean;type?:string}[]}));expect(occurrence.type==='back_forward'||occurrence.events.some(e=>e.persisted)).toBe(true);console.log('Real history return observation:',occurrence)
  await close(page);await page.goForward({waitUntil:'commit'});await expect(page).toHaveTitle('Private QA away page');await page.goBack({waitUntil:'commit'});await visible(page);await close(page)
  if(!occurrence.events.some(e=>e.persisted)){
    // Native Chromium may decline BFCache under automation. Independently exercise
    // the persisted pageshow listener with an explicitly synthetic event, not a purported hardware/browser restoration.
    await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));await visible(page);await close(page);console.log('BFCache handler explicitly exercised with simulated persisted pageshow; real history was not persisted.')
  }
  await page.goto(away);await page.goto(entry('manual-return','p2-is','summon'));expect(await navType(page)).toBe('navigate');await visible(page);await close(page)
})

test('unchecked or unconfirmed checkbox never persists; checked OK opts out across open tabs and retained browser storage, but not a fresh profile',async({page,context,browser,baseURL})=>{
  await page.goto(entry('first-tab'));await visible(page);await check(page).check();expect((await stored(page)).optout).toBeNull()
  const second=await context.newPage();await second.goto(entry('second-tab','p1-psp','card-fusion'));await visible(second);expect((await stored(second)).optout).toBeNull();await close(second);await expect(warning(page)).toBeVisible();await expect(check(page)).toBeChecked()
  await second.goto(entry('second-new-entry'));await visible(second);await check(second).check();expect((await stored(page)).optout).toBeNull();await close(second);await expect.poll(async()=> (await stored(page)).optout).toBe('1');await expect(warning(page)).toHaveCount(0);expect((await stored(second)).optout).toBe('1')
  await page.reload();await expect(warning(page)).toHaveCount(0);await second.goto(entry('opted-out-reentry','p5s','fusion'));await expect(second.locator('.strikers-fusion')).toBeVisible();await expect(warning(second)).toHaveCount(0)
  const third=await context.newPage();await third.goto(entry('third-tab','p3r'));await expect(third.locator('.dossier h1')).toBeVisible();await expect(warning(third)).toHaveCount(0);expect((await stored(third)).optout).toBe('1')
  const saved=await context.storageState();const retained=await browser.newContext({storageState:saved});try{await restrict(retained,baseURL!);const p=await retained.newPage();await p.goto(new URL(entry('retained-profile'),baseURL!).href);await expect(p.locator('.dossier h1')).toBeVisible();await expect(warning(p)).toHaveCount(0);expect((await stored(p)).optout).toBe('1')}finally{await retained.close()}
  const clean=await browser.newContext({storageState:{cookies:[],origins:[]}});try{await restrict(clean,baseURL!);const p=await clean.newPage();await p.goto(new URL(entry('new-browser-profile'),baseURL!).href);await visible(p);expect((await stored(p)).optout).toBeNull()}finally{await clean.close()}
  await third.close();await second.close()
})

test('unexpected localStorage opt-out value cannot suppress a notice and checkbox toggle off is non-committing',async({page})=>{
  await page.goto(entry('unexpected'));await visible(page);await close(page);await page.evaluate(k=>localStorage.setItem(k,'true'),optOutKey);await page.goto(entry('bad-value'));await visible(page);await check(page).check();await check(page).uncheck();await close(page);expect((await stored(page)).optout).not.toBe('1');await page.goto(entry('not-permanent'));await visible(page)
})

test('blocked localStorage and sessionStorage fail safely: new entry warning works, current dismissal works and no permanent false promise',async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>{for(const key of ['localStorage','sessionStorage'])Object.defineProperty(window,key,{configurable:true,get(){throw new DOMException('Storage blocked for QA','SecurityError')}})})
  await page.goto(entry('storage-denied'));await visible(page);await check(page).check();await close(page);await expect(page.locator('.dossier h1')).toBeVisible();await page.reload();expect(await navType(page)).toBe('reload');await expect(page.locator('.dossier h1')).toBeVisible();await expect(warning(page)).toHaveCount(0)
  await page.goto(entry('storage-denied-reentry'));await visible(page);await close(page);expect(errors).toEqual([])
})

test('synthetic unavailable navigation timing uses session fallback conservatively without uncaught errors',async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>{const original=performance.getEntriesByType.bind(performance);Object.defineProperty(performance,'getEntriesByType',{configurable:true,value:(type:string)=>type==='navigation'?[]:original(type)});Object.defineProperty(performance,'navigation',{configurable:true,value:undefined})})
  await page.goto(entry('timing-unavailable'));await visible(page);expect(await navType(page)).toBe('unknown');await close(page);await page.reload();await expect(page.locator('.dossier h1')).toBeVisible();await expect(warning(page)).toHaveCount(0);expect((await stored(page)).visit).toBe('dismissed');expect(errors).toEqual([])
})

test('real account Velvet theme and late locale reconciliation update warning; browser opt-out is not account data',async({page},info)=>{
  test.setTimeout(80000);await page.goto(entry('account-start'));await visible(page);await close(page);await button(page,en['account.signIn']).click();const modal=page.getByRole('dialog');await modal.getByRole('button',{name:en['account.createAccount'],exact:true}).click();const id=randomUUID();await modal.getByLabel(en['account.displayName']).fill('Warning QA');await modal.getByLabel(en['account.email']).fill(id+'@example.com');await modal.getByLabel(en['account.password']).fill('Test-only-'+id);const register=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST');await modal.locator('button.primary').click();expect((await register).status()).toBe(201);await expect(button(page,en['account.profile'])).toBeVisible()
  await button(page,en['account.preferences']).click();const prefs=page.getByRole('dialog');await prefs.getByLabel(en['account.velvetTheme']).check();await prefs.getByRole('combobox',{name:en['common.language']}).selectOption('ru');const patch=page.waitForResponse(r=>r.url().endsWith('/api/me')&&r.request().method()==='PATCH');await prefs.getByRole('button',{name:en['account.savePreferences'],exact:true}).click();expect((await patch).status()).toBe(200);await expect(page.locator('html')).toHaveAttribute('lang','ru');await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet')
  await page.goto(entry('velvet-signed-in','p5s','fusion'));await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet');await visible(page,'ru');for(const width of [390,517,1440])await geometry(page,'ru',width);await page.setViewportSize({width:390,height:844});await page.screenshot({path:info.outputPath('warning-ru-velvet-phone.png')});const before=await(await page.request.get('/api/me')).json();await check(page,'ru').check();await close(page,'ru');expect(await(await page.request.get('/api/me')).json()).toEqual(before);expect((await stored(page)).optout).toBe('1')
  await button(page,ru['account.profile']).click();await button(page,ru['account.signOut']).click();await expect(button(page,en['account.signIn'])).toBeVisible();await page.goto(entry('signed-out-new-visit','p2-ep','compendium/Pixie'));await expect(page.locator('.dossier h1')).toBeVisible();await expect(warning(page)).toHaveCount(0);expect((await stored(page)).optout).toBe('1')
})

for(const locale of ['en','ru','ja','ko'] as Locale[]){
  test(locale+': notice on every actual edition game theme and narrow/desktop viewport, no old or unverified locale text',async({page},info)=>{
    test.setTimeout(120000);await page.addInitScript(locale=>localStorage.setItem('velvet-locale',locale),locale)
    for(const game of editions){await page.goto(entry(locale+'-'+game,game,'compendium/Pixie'));await visible(page,locale);await expect(page.locator('html')).toHaveAttribute('lang',locale);await expect(page.locator('.app')).toHaveAttribute('data-game',game);await expect(page.locator('.app')).toHaveAttribute('data-theme','game');await expect(page.locator('.dossier h1')).toBeVisible();for(const width of [390,517,1440])await geometry(page,locale,width);if(game==='p5s'){await page.setViewportSize({width:390,height:844});await page.screenshot({path:info.outputPath('warning-'+locale+'-p5s-phone.png')})}await close(page,locale);expect((await stored(page)).optout).toBeNull()}
    await page.reload();await expect(page.locator('.dossier h1')).toBeVisible();await expect(warning(page)).toHaveCount(0)
    console.log(locale+' actual profile notice geometry: '+editions.length+' editions x 3 widths')
  })
}