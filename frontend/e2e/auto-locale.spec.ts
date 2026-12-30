import {expect,test,type Page,type BrowserContext} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {en,type Messages} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'

type Locale='en'|'ru'|'ja'|'ko'
const dictionaries:Record<Locale,Messages>={en,ru,ja,ko}
const key='velvet-locale',optOutKey='velvet-visit-warning-optout',stateKey='velvet-visit-warning-state'
const notice=(p:Page)=>p.locator('dialog.visit-warning')
const button=(p:Page,l:Locale,k:keyof Messages)=>p.getByRole('button',{name:dictionaries[l][k],exact:true})
const url=(label:string)=>'/?qa-auto-locale='+encodeURIComponent(label)+'#/p5r/compendium/Alice'

test.use({storageState:{cookies:[],origins:[]}})
test.beforeEach(async({context,baseURL})=>restrict(context,baseURL!))
async function restrict(context:BrowserContext,baseURL:string){await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===new URL(baseURL).origin?r.continue():r.abort())}
// Document-local observation starts before app scripts; records only active modal text
// and app language after a render mutation. No user browser or real profile involved.
async function observeFirstNotice(p:Page){await p.addInitScript(()=>{
  const out:{title:string,body:string,lang:string}[]=[];(window as any).__qaNotices=out
  const capture=()=>{const d=document.querySelector<HTMLDialogElement>('dialog.visit-warning[open]');if(!d)return;const s={title:d.querySelector('h2')?.textContent?.trim()??'',body:d.querySelector('p')?.textContent?.trim()??'',lang:document.querySelector('.app')?.getAttribute('lang')??''};if(!out.some(x=>x.title===s.title&&x.body===s.body&&x.lang===s.lang))out.push(s)}
  new MutationObserver(capture).observe(document,{subtree:true,childList:true,attributes:true,characterData:true})
})}
async function stored(p:Page){return p.evaluate(({key,optOutKey,stateKey})=>({locale:localStorage.getItem(key),optout:localStorage.getItem(optOutKey),visit:sessionStorage.getItem(stateKey)}),{key,optOutKey,stateKey})}
async function visible(p:Page,l:Locale,onlyFirst=true){const d=dictionaries[l];await expect(p.locator('html')).toHaveAttribute('lang',l);await expect(p.locator('.app')).toHaveAttribute('lang',l);const modal=p.getByRole('dialog',{name:d['visitWarning.title'],exact:true});await expect(modal).toBeVisible();await expect(modal.getByText(d['visitWarning.body'],{exact:true})).toBeVisible();await expect(modal.getByRole('checkbox',{name:d['visitWarning.optOut']})).not.toBeChecked();await expect(modal.getByRole('button',{name:d['visitWarning.ok'],exact:true})).toBeFocused();if(onlyFirst){const actual=await p.evaluate(()=>(window as any).__qaNotices);if(actual!==undefined)expect(actual).toEqual([{title:d['visitWarning.title'],body:d['visitWarning.body'],lang:l}])}}
async function acknowledge(p:Page,l:Locale,permanent=false){const modal=p.getByRole('dialog',{name:dictionaries[l]['visitWarning.title'],exact:true});if(permanent)await modal.getByRole('checkbox').check();await modal.getByRole('button',{name:dictionaries[l]['visitWarning.ok'],exact:true}).click();await expect(notice(p)).toHaveCount(0)}
async function pageLanguage(p:Page,l:Locale){await expect(p.locator('html')).toHaveAttribute('lang',l);await expect(p.locator('.app')).toHaveAttribute('lang',l);await expect(p.getByRole('heading',{name:dictionaries[l]['catalog.baseStats']})).toBeVisible();await expect(p.locator('header.masthead').getByRole('button',{name:dictionaries[l]['common.language'],exact:true})).toBeVisible();await expect.poll(()=>p.title()).toContain(dictionaries[l]['nav.compendium'])}
async function choose(p:Page,from:Locale,to:Locale){await p.locator('header.masthead').getByRole('button',{name:dictionaries[from]['common.language'],exact:true}).click();const modal=p.getByRole('dialog',{name:dictionaries[from]['common.languageChoose']});const selected=modal.locator('button.language-option[lang="'+from+'"]');await expect(selected).toHaveAttribute('aria-pressed','true');await expect(modal.locator('button.language-option')).toHaveCount(4);await modal.locator('button.language-option[lang="'+to+'"]').click();await expect(modal).toHaveCount(0);await pageLanguage(p,to)}

for(const [browserLocale,wanted] of [['en-US','en'],['ru-RU','ru'],['ja-JP','ja'],['ko-KR','ko'],['de-DE','en']] as [string,Locale][]){
  test.describe('native browser locale '+browserLocale,()=>{test.use({locale:browserLocale})
    test('fresh visit selects '+wanted+' for the first warning and page, without writing a preference',async({page},info)=>{
      await observeFirstNotice(page);await page.setViewportSize({width:390,height:844});await page.goto(url(browserLocale));expect(await page.evaluate(()=>navigator.language)).toBe(browserLocale);await visible(page,wanted);expect(await stored(page)).toEqual({locale:null,optout:null,visit:'pending'});await page.screenshot({path:info.outputPath('first-notice-'+wanted+'.png')});await acknowledge(page,wanted);await pageLanguage(page,wanted);expect((await stored(page)).locale).toBeNull();await page.reload();await pageLanguage(page,wanted);await expect(notice(page)).toHaveCount(0);expect(await stored(page)).toEqual({locale:null,optout:null,visit:'dismissed'});await page.goto(url(browserLocale+'-new'));await visible(page,wanted);expect((await stored(page)).locale).toBeNull();await acknowledge(page,wanted)
    })
  })
}

type BrowserOverride={languages?:unknown,language?:unknown,languagesThrows?:boolean,languageThrows?:boolean,intl?:'missing'|'throws',storageDenied?:boolean,stored?:string}
async function simulatedBrowser(p:Page,o:BrowserOverride){await p.addInitScript(o=>{
  for(const field of ['languages','language'] as const){const denied=o[field==='languages'?'languagesThrows':'languageThrows'];if(denied)Object.defineProperty(navigator,field,{configurable:true,get(){throw new Error('QA navigator getter unavailable')}});else if(Object.prototype.hasOwnProperty.call(o,field))Object.defineProperty(navigator,field,{configurable:true,value:o[field]})}
  if(o.intl==='missing')Object.defineProperty(Intl,'getCanonicalLocales',{configurable:true,value:undefined})
  if(o.intl==='throws')Object.defineProperty(Intl,'getCanonicalLocales',{configurable:true,value:()=>{throw new RangeError('QA Intl unavailable')}})
  if(o.stored!==undefined)localStorage.setItem('velvet-locale',o.stored)
  if(o.storageDenied)Object.defineProperty(window,'localStorage',{configurable:true,get(){throw new DOMException('QA Storage blocked','SecurityError')}})
},o)}

const simulatedCases:{label:string,options:BrowserOverride,expected:Locale}[]=[
  {label:'first supported browser list tag beats primary fallback',options:{languages:['de-DE','fr-FR','jA-jp','ru-RU'],language:'ko-KR'},expected:'ja'},
  {label:'unsupported list falls back to independent primary language',options:{languages:['zh-Hans','de-DE'],language:'ko-KR'},expected:'ko'},
  {label:'corrupt preference and malformed/nonstring tags do not block later valid tag',options:{languages:['ru-RU-?',null,7,'ko_KR','ja-JP'],language:'ru-RU',stored:'RU'},expected:'ja'},
  {label:'denied list getter uses primary language',options:{languagesThrows:true,language:'ru-RU'},expected:'ru'},
  {label:'non-array list and malformed primary use English',options:{languages:{0:'ja-JP',length:1},language:'not_a_tag'},expected:'en'},
  {label:'both navigator getters denied use English',options:{languagesThrows:true,languageThrows:true},expected:'en'},
  {label:'unavailable Intl locale validator falls back safely',options:{languages:['ru-RU'],language:'ja-JP',intl:'missing'},expected:'en'},
  {label:'throwing Intl locale validator falls back safely',options:{languages:['ja-JP'],language:'ko-KR',intl:'throws'},expected:'en'},
  {label:'denied local storage still takes supported browser preference',options:{languages:['ru-RU'],language:'en-US',storageDenied:true},expected:'ru'},
]
for(const c of simulatedCases)test('synthetic unavailable/malformed environment: '+c.label,async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));await observeFirstNotice(page);await simulatedBrowser(page,c.options);await page.goto(url(c.label));await visible(page,c.expected);await acknowledge(page,c.expected);await pageLanguage(page,c.expected);if(!c.options.storageDenied)expect((await stored(page)).locale).toBe(c.options.stored??null);expect(errors).toEqual([])
})

test.describe('explicit guest choice and account override under Russian browser',()=>{test.use({locale:'ru-RU'})
  test('explicit guest choice outranks browser after reload, new visit and retained storage; checkbox only affects notice',async({page,context,browser,baseURL})=>{
    await observeFirstNotice(page);await page.goto(url('explicit'));await visible(page,'ru');await acknowledge(page,'ru');await pageLanguage(page,'ru');await choose(page,'ru','ko');expect((await stored(page)).locale).toBe('ko');await page.reload();await pageLanguage(page,'ko');await expect(notice(page)).toHaveCount(0);await page.goto(url('explicit-reentry'));await visible(page,'ko');await acknowledge(page,'ko',true);expect(await stored(page)).toEqual({locale:'ko',optout:'1',visit:'dismissed'});
    // New private profile restored from the explicit choices, with conflicting UA locale.
    const retained=await browser.newContext({locale:'ja-JP',storageState:await context.storageState()});try{await restrict(retained,baseURL!);const p=await retained.newPage();await p.goto(new URL(url('retained'),baseURL!).href);expect(await p.evaluate(()=>navigator.language)).toBe('ja-JP');await pageLanguage(p,'ko');await expect(notice(p)).toHaveCount(0);expect((await stored(p)).locale).toBe('ko')}finally{await retained.close()}
  })

  test('unrelated guest preferences do not persist inferred locale; an explicit Profile selection does',async({page})=>{
    await observeFirstNotice(page);await page.goto(url('guest-preferences'));await visible(page,'ru');await acknowledge(page,'ru');await pageLanguage(page,'ru');expect((await stored(page)).locale).toBeNull();
    await button(page,'ru','account.preferences').click();let prefs=page.getByRole('dialog',{name:ru['account.preferences']});await expect(prefs.getByRole('combobox',{name:ru['common.language']})).toHaveValue('ru');await prefs.getByLabel(ru['account.velvetTheme']).check();await prefs.getByLabel(ru['account.interfaceSounds']).check();await prefs.getByRole('button',{name:ru['account.savePreferences'],exact:true}).click();await expect(prefs).toHaveCount(0);await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet');await pageLanguage(page,'ru');expect((await stored(page)).locale).toBeNull();
    await button(page,'ru','account.preferences').click();prefs=page.getByRole('dialog',{name:ru['account.preferences']});await expect(prefs.getByRole('combobox',{name:ru['common.language']})).toHaveValue('ru');await prefs.getByRole('combobox',{name:ru['common.language']}).selectOption('ja');await prefs.getByRole('button',{name:ru['account.savePreferences'],exact:true}).click();await pageLanguage(page,'ja');expect((await stored(page)).locale).toBe('ja');await page.reload();await pageLanguage(page,'ja');await expect(notice(page)).toHaveCount(0)
  })
  test('real account preference overrides guest/browser; delayed initial account hydration has no wrong-language notice, and account B stays isolated',async({page})=>{
    test.setTimeout(100000);await observeFirstNotice(page);await page.goto(url('account-a'));await visible(page,'ru');await acknowledge(page,'ru');await pageLanguage(page,'ru');await choose(page,'ru','ko');const id=randomUUID(),password='QA-only-'+id;const a='auto-locale-a-'+id+'@example.com',b='auto-locale-b-'+id+'@example.com';
    async function signIn(locale:Locale,email:string,name?:string){const d=dictionaries[locale];await button(page,locale,'account.signIn').click();const modal=page.getByRole('dialog');if(name){await modal.getByRole('button',{name:d['account.createAccount'],exact:true}).click();await modal.getByLabel(d['account.displayName']).fill(name)}await modal.getByLabel(d['account.email']).fill(email);await modal.getByLabel(d['account.password']).fill(password);const response=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith(name?'/api/auth/register':'/api/auth/login'));await modal.locator('button.primary').click();expect((await response).status()).toBe(name?201:200)}
    async function logout(l:Locale){await button(page,l,'account.profile').click();await button(page,l,'account.signOut').click();await expect(button(page,'ko','account.signIn')).toBeVisible();await pageLanguage(page,'ko')}
    await signIn('ko',a,'Auto locale A');await expect(button(page,'ko','account.profile')).toHaveText('Auto locale A');await choose(page,'ko','ja');expect((await(await page.request.get('/api/me')).json()).preferences.locale).toBe('ja');expect((await stored(page)).locale).toBe('ko');
    // Saving only the account theme must preserve the already stored explicit locale;
    // assert the real PATCH body omits locale rather than rewriting the old value.
    await button(page,'ja','account.profile').click();const preferences=page.getByRole('dialog',{name:ja['account.profile']});await expect(preferences.getByRole('combobox',{name:ja['common.language']})).toHaveValue('ja');await preferences.getByLabel(ja['account.velvetTheme']).check();const changed=page.waitForResponse(r=>r.url().endsWith('/api/me')&&r.request().method()==='PATCH');await preferences.getByRole('button',{name:ja['account.savePreferences'],exact:true}).click();const saved=await changed;expect(saved.status()).toBe(200);expect(saved.request().postDataJSON().preferences).not.toHaveProperty('locale');await expect(preferences).toHaveCount(0);await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet');expect((await(await page.request.get('/api/me')).json()).preferences.locale).toBe('ja');
    let release!:()=>void,arrival!:()=>void;const hold=new Promise<void>(r=>release=r),arrived=new Promise<void>(r=>arrival=r);await page.route('**/api/me',async r=>{if(r.request().method()==='GET'){arrival();await hold}await r.continue()});
    try{await page.goto(url('account-a-delayed'));await arrived;await expect(page.locator('.app')).toBeVisible();await page.waitForTimeout(300);await expect(notice(page)).toHaveCount(0);expect(await page.evaluate(()=>(window as any).__qaNotices)).toEqual([])}finally{release()}
    await visible(page,'ja');await acknowledge(page,'ja');await pageLanguage(page,'ja');await expect(button(page,'ja','account.profile')).toHaveText('Auto locale A');await page.unroute('**/api/me');await logout('ja');
    await signIn('ko',b,'Auto locale B');await expect(button(page,'ko','account.profile')).toHaveText('Auto locale B');expect((await(await page.request.get('/api/me')).json()).preferences.locale).toBeUndefined();await choose(page,'ko','ru');expect((await(await page.request.get('/api/me')).json()).preferences.locale).toBe('ru');expect((await stored(page)).locale).toBe('ko');await logout('ru');await signIn('ko',a);await expect(button(page,'ja','account.profile')).toHaveText('Auto locale A');await pageLanguage(page,'ja');expect((await stored(page)).locale).toBe('ko');
  })

  test('explicit simulated initial profile failure falls back to browser without losing the warning',async({page})=>{
    await observeFirstNotice(page);await page.route('**/api/me',r=>r.fulfill({status:503,json:{detail:'QA synthetic unavailable profile'}}));await page.goto(url('profile-failure'));await visible(page,'ru');await acknowledge(page,'ru');await pageLanguage(page,'ru');expect((await stored(page)).locale).toBeNull()
  })
  test('initial hung profile does not block the warning indefinitely; resolving it later does not reopen notice',async({page})=>{
    let release!:()=>void;const hold=new Promise<void>(r=>release=r);await observeFirstNotice(page);await page.route('**/api/me',async r=>{await hold;await r.continue()});try{await page.goto(url('profile-hung'));await visible(page,'ru');await acknowledge(page,'ru');await expect(page.locator('header.masthead').getByRole('button',{name:ru['common.language'],exact:true})).toBeVisible();await expect(button(page,'ru','account.signIn')).toBeDisabled();await expect(page.locator('html')).toHaveAttribute('lang','ru');expect((await stored(page)).locale).toBeNull()}finally{release()};await expect(button(page,'ru','account.signIn')).toBeEnabled();await expect(notice(page)).toHaveCount(0);await pageLanguage(page,'ru')
  })
})
