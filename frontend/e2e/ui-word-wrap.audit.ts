import { expect,test,type Page } from '@playwright/test'
import { writeFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { en,type Messages } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ja } from '../src/i18n/ja'
import { ko } from '../src/i18n/ko'

type Locale='en'|'ru'|'ja'|'ko'
type FusionEdition='p5r'|'p5'|'p3r'|'p3'|'p4'|'p4g'|'p3-fes'|'p3p'
type Edition=FusionEdition|'p2-is'|'p2-ep'|'p1-ps1'|'p1-psp'|'p5s'
const dictionaries:Record<Locale,Messages>={en,ru,ja,ko}
const native={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const widths=[390,517,768,1440]
const persona:Record<FusionEdition,string>={p5r:'Alilat',p5:'Alice',p3r:'Orpheus',p3:'Orpheus','p3-fes':'Orpheus',p3p:'Orpheus',p4:'Izanagi-no-Okami',p4g:'Izanagi-no-Okami'}
const routeTree:Record<FusionEdition,string>={p5r:'Alilat',p5:'Alice',p3r:'Jack Frost',p3:'Lamia','p3-fes':'Lamia',p3p:'Lamia',p4:'Thor',p4g:'Thor'}
const routeBuild:Record<FusionEdition,{target:string;skill:string}>={p5r:{target:'Incubus',skill:'Eiha'},p5:{target:'Kelpie',skill:'Agi'},p3r:{target:'Silky',skill:'Rakunda'},p3:{target:'Nekomata',skill:'Bash'},'p3-fes':{target:'Nekomata',skill:'Bash'},p3p:{target:'Nekomata',skill:'Bash'},p4:{target:'Sandman',skill:'Rakukaja'},p4g:{target:'Sandman',skill:'Rakukaja'}}
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
// Opt-in audit gates by default. Use FUSION_WRAP_GATE=0 only to measure a known baseline.
const gate=process.env.FUSION_WRAP_GATE!=='0'

test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))
async function localeTo(page:Page,locale:Locale){
  if(locale==='en')return
  await button(page,en['common.language']).click()
  await page.getByRole('dialog',{name:en['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+native[locale]+'(?:\\s+'+locale.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',locale)
}
async function audit(page:Page,label:string){
  await page.evaluate(async()=>{await document.fonts.ready;await new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))})
  return page.evaluate(lab=>{
    const issues:{category:string;selector:string;text:string;word:string;fragments:string[];font:string;width:number;wrap:string;breakRule:string}[]=[]
    const clips:{category:string;selector:string;text:string;width:number;scroll:number}[]=[]
    const seen=new Set<string>()
    const tokenPattern=/[\p{Script=Latin}\p{Script=Cyrillic}\p{M}]+(?:['’][\p{Script=Latin}\p{Script=Cyrillic}\p{M}]+)*/gu
    const category=(el:HTMLElement)=>{
      const pairs:[string,string][]=[['.masthead .nav-item','navigation'],['.masthead','header'],['.match dd','affinity-response'],['.match dt','affinity-type'],['.poster h1','poster-title'],['.poster-meta','poster-meta'],['.poster-ctas','poster-action'],['.trait-strip','trait-controls'],['.stats,.stat,.attributes','stats'],['.vc-node','tree-node'],['.vc-inspector','tree-inspector'],['.vc-actions,.vc-canvas-tools','tree-controls'],['.recipe-list,.recipe-page-controls','recipe-list'],['.persona-row','catalog-row'],['.index-top','search-filter'],['.skill-list,.skill-search,.loadout','build-skills'],['.ingredient,.form','calculator-form'],['.outcome','fusion-result'],['.source,.source-language,.canonical-name,.source-disclosure,.summon-raw','provenance'],['.summon-target','summon-target'],['.summon-route,.summon-result,.summon-holdings','summon-content'],['.strikers-match,.strikers-cascade,.strikers-recipe,.strikers-inventory','strikers-content'],['.spell-result,.spell-card-info,.spell-totem-note','card-content'],['dialog','dialog'],['button','button'],['h1,h2,h3','heading'],['.tool-page','tool-text'],['.dossier','dossier-text'],['main','main-text']]
      return pairs.find(([sel])=>el.closest(sel))?.[1]??'other'
    }
    function visible(el:HTMLElement){
      if(!el.getClientRects().length)return false
      for(let cur:HTMLElement|null=el;cur;cur=cur.parentElement){const cs=getComputedStyle(cur);if(cs.display==='none'||cs.visibility==='hidden'||Number(cs.opacity)===0)return false}
      return true
    }
    function inverseTransform(el:HTMLElement){
      let m=new DOMMatrix()
      for(let cur:HTMLElement|null=el;cur;cur=cur.parentElement){const t=getComputedStyle(cur).transform;if(t!=='none')m=new DOMMatrix(t).multiply(m)}
      try{return m.inverse()}catch{return new DOMMatrix()}
    }
    function selector(el:HTMLElement){
      const row=[];for(let cur:HTMLElement|null=el;cur&&row.length<3;cur=cur.parentElement){const cls=[...cur.classList].filter(x=>!x.startsWith('react-flow__')).slice(0,3).join('.');row.unshift(cur.tagName.toLowerCase()+(cls?'.'+cls:''))}
      return row.join(' > ')
    }
    // Limit repeated scroll lists to representative first rows; UI blocks outside
    // those lists are all inspected. This avoids thousands of duplicate recipe rows.
    const repeated=[['.index-rows','.persona-row',16],['.recipe-list','button',20],['.vc-recipes','button',20],['.skill-list','button',16],['.summon-targets','.summon-target',16],['.strikers-recipe-list','.strikers-recipe',20],['.strikers-inventory','div',20]] as const
    function bounded(el:HTMLElement){for(const [list,item,max] of repeated){const box=el.closest(list),child=el.closest(item);if(box&&child&&![...box.querySelectorAll(item)].slice(0,max).includes(child))return false}return true}
    const tree=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let node:Node|null;let inspected=0
    while((node=tree.nextNode())){
      const text=node.textContent??'',el=node.parentElement
      if(!el||!text.trim()||!el.closest('header.masthead,main,dialog[open]')||(el.closest('script,style,svg,option,textarea,.sr-only')||(el.closest('[aria-hidden="true"]')&&!el.closest('.match dd [aria-hidden="true"]')))||!bounded(el)||!visible(el))continue
      const cat=category(el);const css=getComputedStyle(el);const width=Math.round(el.getBoundingClientRect().width*10)/10
      const full=document.createRange();full.selectNodeContents(node);if(!full.getClientRects().length)continue
      inspected++
      const inv=inverseTransform(el)
      for(const match of text.matchAll(tokenPattern)){
        const word=match[0];if([...word].length<3)continue
        const range=document.createRange();range.setStart(node,match.index!);range.setEnd(node,match.index!+word.length)
        const rects=[...range.getClientRects()].filter(r=>r.width>0&&r.height>0)
        if(rects.length<2)continue
        const lines:number[]=[]
        for(const rect of rects){const y=inv.transformPoint(new DOMPoint((rect.left+rect.right)/2,(rect.top+rect.bottom)/2)).y;if(!lines.some(v=>Math.abs(v-y)<2))lines.push(y)}
        if(lines.length<2)continue
        const fragments=lines.map(()=> '')
        for(const {segment,index} of new Intl.Segmenter('en',{granularity:'grapheme'}).segment(word)){
          const gr=document.createRange();gr.setStart(node,match.index!+index);gr.setEnd(node,match.index!+index+segment.length)
          const r=gr.getClientRects()[0];if(!r)continue
          const y=inv.transformPoint(new DOMPoint((r.left+r.right)/2,(r.top+r.bottom)/2)).y
          const li=lines.reduce((best,n,i)=>Math.abs(n-y)<Math.abs(lines[best]-y)?i:best,0);fragments[li]+=segment
        }
        const key=cat+'|'+selector(el)+'|'+text.trim()+'|'+word+'|'+fragments.join('|')
        if(!seen.has(key)){seen.add(key);issues.push({category:cat,selector:selector(el),text:text.trim().slice(0,100),word,fragments,font:css.fontSize,width,wrap:css.overflowWrap,breakRule:css.wordBreak})}
      }
      // Fixed-width hidden text without intended ellipsis is a possible real clip,
      // unlike scrollable list content or deliberate native select ellipsis.
      if((css.overflowX==='hidden'||css.overflowX==='clip')&&css.textOverflow!=='ellipsis'&&el.clientWidth>0&&el.scrollWidth>el.clientWidth+3&&!el.closest('.react-flow__viewport,.index-rows,.recipe-list,.vc-recipes')){
        const key='clip|'+cat+'|'+selector(el)+'|'+text.trim()
        if(!seen.has(key)){seen.add(key);clips.push({category:cat,selector:selector(el),text:text.trim().slice(0,100),width:el.clientWidth,scroll:el.scrollWidth})}
      }
    }
    const nav=[...document.querySelectorAll<HTMLElement>('.masthead nav .nav-item')].map(e=>{const r=e.getBoundingClientRect();return {text:e.textContent?.trim()??'',width:r.width,height:r.height}})
    const affinities=[...document.querySelectorAll<HTMLElement>('.affinities .match')].filter(e=>e.getClientRects().length).map(e=>({response:e.dataset.response??'',text:(e.querySelector('dd [aria-hidden="true"]')??e.querySelector('dd'))?.textContent?.trim()??'',title:e.querySelector('dd')?.getAttribute('title')??'',fullAT:e.querySelector('dd .sr-only')?.textContent?.trim()??''}))
    const treeTitles=[...document.querySelectorAll<HTMLElement>('.vc-tile-main strong')].filter(e=>e.getClientRects().length).map(e=>({text:e.textContent?.trim()??'',width:e.clientWidth,scroll:e.scrollWidth}))
    return {label:lab,viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,inspected,issues,clips,nav,affinities,treeTitles}
  },label)
}
function assertSemanticLabels(result:Awaited<ReturnType<typeof audit>>,locale:Locale){
  const m=dictionaries[locale],label=result.label
  const tarot=/\/p2-(?:is|ep)\//.test(label)
  const spell=/\/p1-(?:ps1|psp)\//.test(label)
  const strikers=/\/p5s\//.test(label)
  expect.soft(result.nav.map(n=>n.text),label+' complete navigation labels').toEqual(spell?[m['nav.compendium'],m['nav.cardFusion'],m['nav.collection']]:tarot?[m['nav.compendium'],m['nav.summon'],m['nav.collection']]:strikers?[m['nav.compendium'],m['nav.fusion'],m['nav.collection']]:[m['nav.compendium'],m['nav.fusion'],m['nav.tree'],m['nav.build'],m['nav.collection']])
  expect.soft(result.nav.every(n=>n.height>=43&&n.width>=43),label+' navigation touch geometry').toBe(true)
  const key:Record<string,string>={weak:'affinity.weak',resist:'affinity.resist',null:'affinity.null',repel:'affinity.repel',drain:'affinity.drain',neutral_50:'affinity.neutral50Short'}
  for(const a of result.affinities){
    if(tarot||spell||strikers){
      const [kind,value]=a.response.split('_'),fullResponse=m[('affinity.'+kind) as keyof Messages],short=kind==='resist'?m['affinity.resistCompact']:fullResponse
      const format=(template:string,response:string)=>template.replace('{response}',response).replace('{value}',value??'')
      const visible=value===undefined?fullResponse:format(m['p2.affinityCoefficientShort'],short),full=value===undefined?fullResponse:format(m['p2.affinityCoefficient'],fullResponse)
      expect.soft(a.text,label+' precise visible coefficient '+a.response).toBe(visible)
      expect.soft(a.title,label+' complete tooltip '+a.response).toBe(full)
      expect.soft(a.fullAT,label+' complete screen-reader coefficient '+a.response).toBe(full)
      continue
    }
    const expected=a.response==='neutral'?'—':a.response==='resist'?m['affinity.resistCompact']:m[key[a.response] as keyof Messages]
    expect.soft(a.text,label+' visible affinity label '+a.response).toBe(expected)
    if(a.response==='resist'){
      expect.soft(a.title,label+' full resistance tooltip').toBe(m['affinity.resist'])
      if(locale==='ru')expect.soft(a.fullAT,label+' full screen-reader resistance text').toBe(m['affinity.resist'])
      expect.soft(m['affinity.resistCompact'],label+' compact only in RU').toBe(locale==='ru'?'Сопр.':m['affinity.resist'])
    }
  }
  expect.soft(result.treeTitles.filter(n=>n.width>0&&n.scroll>n.width+3),label+' tree title horizontal clipping').toEqual([])
}
function actionable(result:Awaited<ReturnType<typeof audit>>){
  // Unbounded raw provenance/URLs and user-created titles are not blanket CSS
  // policy targets. The audited built-in labels and names are actionable.
  return result.issues.filter(row=>row.category!=='provenance')
}

// First, a fast exact reproduction of the reported Russian affinity cell.
test('RU Golden resistance compact cells and navigation',async({page},info)=>{
  await page.setViewportSize({width:390,height:844});await page.goto('/#/p4g/compendium/Izanagi-no-Okami');await expect(page.locator('.dossier h1')).toBeVisible();await localeTo(page,'ru')
  const results=[]
  for(const width of widths){
    await page.setViewportSize({width,height:width===390?844:900})
    const a=await audit(page,`ru/p4g/compendium/${width}`);results.push(a)
    const resist=a.issues.filter(x=>x.category==='affinity-response'&&x.word.toLowerCase()==='сопротивление')
    console.log('RU Golden',width,'resistance:',JSON.stringify(resist),'other:',a.issues.filter(x=>x.category==='navigation').map(x=>x.word+':'+x.fragments.join('|')).join(','))
    if(gate){expect(actionable(a)).toEqual([]);expect(a.documentWidth-a.viewport).toBeLessThanOrEqual(1);expect(a.affinities.filter(v=>v.response==='resist')).toHaveLength(5);assertSemanticLabels(a,'ru');for(const dd of await page.locator('.match[data-response="resist"] dd').all()){
      const compact=dd.locator('[aria-hidden="true"]');await expect(compact).toHaveText('Сопр.');await expect(compact).toBeVisible()
      await expect(dd).toHaveAttribute('title','Сопротивление');const hidden=dd.locator('.sr-only');await expect(hidden).toHaveText('Сопротивление')
      const hid=await hidden.evaluate(el=>({width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height,overflow:getComputedStyle(el).overflow,position:getComputedStyle(el).position}))
      expect(hid.width).toBeLessThanOrEqual(1.1);expect(hid.height).toBeLessThanOrEqual(1.1);expect(hid.overflow).toBe('hidden');expect(hid.position).toBe('absolute')
      const snapshot=await dd.ariaSnapshot();expect(snapshot).toContain('Сопротивление');expect(snapshot).not.toContain('Сопр.')
    }}
    if(width===390||width===517)await page.screenshot({path:info.outputPath(`ru-golden-affinity-${width}.png`),fullPage:true})
  }
  writeFileSync(info.outputPath('exact-resistance-audit.json'),JSON.stringify(results,null,2))
})

for(const locale of ['ru','en','ja','ko'] as Locale[]){
  test(`${locale}: controlled UI word-wrap and layout matrix`,async({page},info)=>{
    test.setTimeout(240_000);await page.emulateMedia({reducedMotion:'reduce'});await page.setViewportSize({width:1440,height:900})
    await page.goto('/#/p4g/compendium/Izanagi-no-Okami');await expect(page.locator('.dossier h1')).toBeVisible();await localeTo(page,locale)
    const m=dictionaries[locale],results:Awaited<ReturnType<typeof audit>>[]=[]
    async function record(edition:Edition,view:string,width:number){
      await page.setViewportSize({width,height:width===390?844:900})
      const a=await audit(page,`${locale}/${edition}/${view}/${width}`);results.push(a)
      if((locale==='ru'||locale==='ko')&&width===390&&a.issues.length&&['detail','tree','preferences','calculator','build','index'].includes(view)&&edition==='p4g')
        await page.screenshot({path:info.outputPath(`${locale}-${edition}-${view}-${width}.png`),fullPage:view==='detail'||view==='build'||view==='calculator'})
      if(gate){expect.soft(actionable(a),a.label+' controlled mid-word splits').toEqual([]);expect.soft(a.clips,a.label+' unintended hidden text').toEqual([]);expect.soft(a.documentWidth-a.viewport,a.label+' page overflow').toBeLessThanOrEqual(1);assertSemanticLabels(a,locale)}
    }
    try{
      for(const edition of ['p5r','p5','p3r','p3','p4','p4g','p3-fes','p3p'] as FusionEdition[]){
        const base='/#/'+edition
        await page.goto(base+'/compendium');await expect(page.locator('.app')).toHaveAttribute('data-game',edition)
        const filter=page.getByRole('button',{name:m['catalog.moreFilters'],exact:true});if(await filter.isVisible())await filter.click()
        for(const width of widths)await record(edition,'index',width)
        await page.goto(base+'/compendium/'+encodeURIComponent(persona[edition]));await expect(page.locator('.dossier h1')).toBeVisible()
        for(const width of widths)await record(edition,'detail',width)
        await page.goto(base+'/build/'+encodeURIComponent(persona[edition]));await expect(page.locator('.tool-page h1')).toBeVisible()
        for(const width of widths)await record(edition,'build',width)
        // Real two-layer inherited skill witness in each edition and locale.
        // This is additional coverage, not a replacement for the existing Build view.
        const routeCase=routeBuild[edition]
        await page.goto(base+'/build/'+encodeURIComponent(routeCase.target));await expect(page.locator('.build-route')).toBeVisible();await expect(page.locator('.choose-skill').first()).toBeVisible()
        const removals=page.locator('.planner > section:first-child .loadout .square');while(await removals.count())await removals.first().click()
        await page.getByRole('searchbox',{name:m['build.searchSkills']}).fill(routeCase.skill)
        const choose=page.locator('.choose-skill').and(page.getByRole('button',{name:new RegExp('^'+routeCase.skill+'(?:\\s|$)')}));await expect(choose).toBeVisible();await choose.click()
        const routePending=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/optimize-build')&&r.request().method()==='POST')
        await page.locator('.build-route').getByRole('button',{name:m['buildRoute.action'],exact:true}).click();expect((await routePending).status()).toBe(200)
        const routeResult=page.locator('[data-build-route-status]');await expect(routeResult).toHaveAttribute('data-build-route-status','found');await expect(routeResult.locator('[data-build-route-node]').first()).toBeVisible()
        const unopened=routeResult.locator('details:not([open]) > summary');while(await unopened.count())await unopened.first().click()
        for(const width of widths)await record(edition,'build-route-result',width)
        await page.goto(base+'/fusion/'+encodeURIComponent(edition==='p4g'||edition==='p4'?'Thor':(edition==='p3'||edition==='p3-fes'||edition==='p3p')?'Lamia':persona[edition]));await expect(page.locator('.tool-page h1')).toBeVisible()
        const recipes=page.locator('.recipe-list button');await expect(recipes.first()).toBeVisible();await recipes.first().click()
        for(const width of widths)await record(edition,'calculator',width)
        await page.goto(base+'/tree/'+encodeURIComponent(routeTree[edition]));await expect(page.locator('.vc-tree .react-flow__node').first()).toBeVisible()
        await expect(page.locator('.vc-inspector h3')).toBeVisible()
        for(const width of widths)await record(edition,'tree',width)
        await button(page,m['account.preferences']).click();await expect(page.getByRole('dialog')).toBeVisible()
        for(const width of widths)await record(edition,'preferences',width)
        await page.getByRole('dialog').getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
      }
      // P2 only has its actual Tarot acquisition mechanic. Preserve all prior
      // fusion-edition states above; add supported title views and real results.
      for(const edition of ['p2-is','p2-ep'] as const){
        const base='/#/'+edition
        await page.goto(base+'/compendium');await expect(page.locator('.app')).toHaveAttribute('data-game',edition)
        const filter=page.getByRole('button',{name:m['catalog.moreFilters'],exact:true});if(await filter.isVisible())await filter.click()
        for(const width of widths)await record(edition,'index',width)
        await page.goto(base+'/compendium/Iris');await expect(page.locator('.dossier h1')).toBeVisible();await expect(page.locator('.affinities .match')).toHaveCount(17);await expect(page.locator('.p2-details')).toBeVisible()
        for(const width of widths)await record(edition,'detail',width)
        await page.goto(base+'/summon/Iris');await expect(page.locator('.summon-route[data-summoning-method="tarot"]')).toBeVisible()
        for(const width of widths)await record(edition,'summon',width)
        const counts=page.locator('.summon-holdings input[type="number"]');await expect(counts).toHaveCount(2);await counts.nth(0).fill('70');await counts.nth(1).fill('2');await page.locator('.summon-holdings input[type="checkbox"]').check()
        const pending=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/summoning-plan')&&r.request().method()==='POST');await button(page,m['p2.checkCards']).click();expect((await pending).status()).toBe(200);await expect(page.locator('.summon-result')).toHaveAttribute('data-summoning-status','card_requirements_met')
        for(const width of widths)await record(edition,'summon-result',width)
        await page.goto(base+'/summon/'+(edition==='p2-is'?'Vulcanus':'Nannar'));await expect(page.locator('.summon-route[data-summoning-method="'+(edition==='p2-is'?'story':'unknown')+'"]')).toBeVisible();await expect(counts).toHaveCount(0)
        for(const width of widths)await record(edition,'summon-nonstandard',width)
        const noTarot=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/summoning-plan')&&r.request().method()==='POST');await button(page,m['p2.checkCards']).click();expect((await noTarot).status()).toBe(200);await expect(page.locator('.summon-result')).toHaveAttribute('data-summoning-status',edition==='p2-is'?'not_applicable':'unverified');await expect(page.locator('.summon-counts')).toHaveCount(0)
        for(const width of widths)await record(edition,'summon-nonstandard-result',width)
        await button(page,m['account.preferences']).click();await expect(page.getByRole('dialog')).toBeVisible()
        for(const width of widths)await record(edition,'preferences',width)
        await page.getByRole('dialog').getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
      }
      // P1 is a separate Spell Card acquisition mechanic. Inspect actual formula
      // results, both grouped affinity grids, the local holdings dialog and
      // unresolved result without adding unsupported modern Tree/Build views.
      for(const edition of ['p1-ps1','p1-psp'] as const){
        const base='/#/'+edition
        await page.goto(base+'/compendium');await expect(page.locator('.app')).toHaveAttribute('data-game',edition)
        const filter=page.getByRole('button',{name:m['catalog.moreFilters'],exact:true});if(await filter.isVisible())await filter.click()
        for(const width of widths)await record(edition,'index',width)
        await page.goto(base+'/compendium/Seimen%20Kongou');await expect(page.locator('.dossier h1')).toBeVisible();await expect(page.locator('.p1-affinities .match')).toHaveCount(28);await expect(page.locator('.p1-details')).toBeVisible()
        for(const width of widths)await record(edition,'detail',width)
        await page.goto(base+'/compendium/Anubis');await expect(page.locator('.p1-affinities [data-response="weak_175"]').first()).toBeVisible();await expect(page.locator('.p1-affinities [data-response="weak_125"]').first()).toBeVisible()
        for(const width of widths)await record(edition,'detail-rare-coefficients',width)
        await page.goto(base+'/card-fusion/Urd');await expect(page.locator('[data-spell-recipe]').first()).toBeVisible()
        for(const width of widths)await record(edition,'card-fusion',width)
        const card=(n:number)=>page.getByRole('combobox',{name:m['p1.cardNumber'].replace('{number}',String(n))})
        await card(1).selectOption('Jack Frost D');await card(2).selectOption('Cait Sith');await page.getByRole('combobox',{name:m['p1.optionalTotem']}).selectOption('Present')
        const reported=page.getByRole('button',{name:m['p1.availableCount'].replace('{count}','0'),exact:true})
        await reported.click();const inventory=page.getByRole('dialog',{name:m['p1.availableCards']});await inventory.getByRole('searchbox',{name:m['p1.findCards']}).fill('Jack Frost')
        for(const width of widths)await record(edition,'card-holdings',width)
        await inventory.getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
        let pending=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/spell-fuse')&&r.request().method()==='POST');await button(page,m['p1.fuseCards']).click();expect((await pending).status()).toBe(200);await expect(page.locator('.spell-result')).toHaveAttribute('data-spell-status','found')
        for(const width of widths)await record(edition,'card-result',width)
        await card(1).selectOption('Aello');await card(2).selectOption('Enku');await page.getByRole('combobox',{name:m['p1.optionalTotem']}).selectOption('Victorian Rune')
        pending=page.waitForResponse(r=>r.url().endsWith('/api/games/'+edition+'/spell-fuse')&&r.request().method()==='POST');await button(page,m['p1.fuseCards']).click();expect((await pending).status()).toBe(200);await expect(page.locator('.spell-result')).toHaveAttribute('data-spell-status','unverified');await expect(page.locator('.spell-result .identity')).toHaveCount(0)
        for(const width of widths)await record(edition,'card-unverified',width)
        await button(page,m['account.preferences']).click();await expect(page.getByRole('dialog')).toBeVisible()
        for(const width of widths)await record(edition,'preferences',width)
        await page.getByRole('dialog').getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
      }

      // P5S has verified fixed recipes, reported levels and a requirement
      // cascade, not the standard Tree/Build mechanic. Exercise actual results.
      {
        const edition='p5s' as const,base='/#/p5s'
        await page.goto(base+'/compendium');await expect(page.locator('.app')).toHaveAttribute('data-game',edition)
        const filter=page.getByRole('button',{name:m['catalog.moreFilters'],exact:true});if(await filter.isVisible())await filter.click()
        for(const width of widths)await record(edition,'index',width)
        await page.goto(base+'/compendium/Arsene');await expect(page.locator('.dossier h1')).toBeVisible();await expect(page.locator('.affinities .match')).toHaveCount(10);await expect(page.locator('.strikers-combos')).toBeVisible()
        for(const width of widths)await record(edition,'detail',width)
        await page.goto(base+'/fusion/Mitra');await expect(page.locator('.strikers-fusion h1')).toBeVisible();await expect(page.locator('[data-strikers-recipe]').first()).toBeVisible()
        for(const width of widths)await record(edition,'fusion',width)
        const ingredient=(n:number)=>page.getByRole('combobox',{name:m['fusion.ingredient'].replace('{number}',String(n))})
        await ingredient(1).selectOption('Setanta');await ingredient(2).selectOption('Principality');const levels=page.locator('.strikers-material input[type="number"]');await levels.nth(0).fill('26');await levels.nth(1).fill('27')
        const direct=page.waitForResponse(r=>r.url().endsWith('/api/games/p5s/strikers-fuse')&&r.request().method()==='POST');await button(page,m['p5s.findMatches']).click();expect((await direct).status()).toBe(200);await expect(page.locator('.strikers-match[data-strikers-level-status="met"]')).toHaveCount(1);await expect(page.locator('.strikers-match[data-strikers-level-status="missing"]')).toHaveCount(1)
        for(const width of widths)await record(edition,'fixed-level-result',width)
        await page.locator('.strikers-cascade').getByRole('button',{name:m['common.countAvailable'].replace('{count}','0'),exact:true}).click();const inventory=page.getByRole('dialog',{name:m['p5s.inventoryTitle']});await expect(inventory).toBeVisible();await inventory.getByRole('searchbox',{name:m['tree.findIngredients']}).fill('Principality');await expect(inventory.locator('.strikers-inventory').getByRole('checkbox')).toHaveCount(1);await inventory.locator('.strikers-inventory').getByRole('checkbox').first().check();await inventory.locator('.strikers-inventory').getByRole('spinbutton').fill('27')
        for(const width of widths)await record(edition,'reported-inventory',width)
        await inventory.getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
        await page.goto(base+'/fusion/Black%20Frost');await expect(page.locator('.strikers-cascade')).toBeVisible();let plan=page.waitForResponse(r=>r.url().endsWith('/api/games/p5s/strikers-plan')&&r.request().method()==='POST');await page.locator('.strikers-cascade').getByRole('button',{name:m['p5s.optimizeCascade'],exact:true}).click();expect((await plan).status()).toBe(200);await expect(page.locator('.strikers-cascade-result')).toHaveAttribute('data-strikers-plan-status','found');await expect(page.locator('[data-strikers-node]')).toHaveCount(6)
        for(const width of widths)await record(edition,'cascade-found',width)
        await page.goto(base+'/fusion/Lucifer');plan=page.waitForResponse(r=>r.url().endsWith('/api/games/p5s/strikers-plan')&&r.request().method()==='POST');await page.locator('.strikers-cascade').getByRole('button',{name:m['p5s.optimizeCascade'],exact:true}).click();const deep=await plan;expect(deep.status()).toBe(200);const deepBody=await deep.json();expect(deepBody.nodes.length).toBeGreaterThan(10);await expect(page.locator('[data-strikers-node]')).toHaveCount(deepBody.nodes.length)
        for(const width of [390,517])await record(edition,'cascade-deep',width)
        await page.goto(base+'/fusion/Arsene');plan=page.waitForResponse(r=>r.url().endsWith('/api/games/p5s/strikers-plan')&&r.request().method()==='POST');await page.locator('.strikers-cascade').getByRole('button',{name:m['p5s.optimizeCascade'],exact:true}).click();expect((await plan).status()).toBe(200);await expect(page.locator('.strikers-cascade-result')).toHaveAttribute('data-strikers-plan-status','no_verified_route')
        for(const width of widths)await record(edition,'cascade-restricted',width)
        await button(page,m['account.preferences']).click();await expect(page.getByRole('dialog')).toBeVisible()
        for(const width of widths)await record(edition,'preferences',width)
        await page.getByRole('dialog').getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
      }

      // Return to the same previous eight-edition view before common dialogs,
      // preserving their existing navigation geometry and assertions.
      await page.goto('/#/p3p/tree/Lamia');await expect(page.locator('.vc-tree .react-flow__node').first()).toBeVisible()
      // Global dialogs use the same structure across editions. Exercise all
      // widths and real synthetic sign-in/Profile with no user account data.
      await button(page,m['nav.chooseGame']).click();await expect(page.getByRole('dialog')).toBeVisible()
      for(const width of widths)await record('p4g','game-chooser',width)
      await page.getByRole('dialog').getByRole('button',{name:m['common.closeDialog'],exact:true}).click()
      await button(page,m['account.signIn']).click();const modal=page.getByRole('dialog');await expect(modal).toBeVisible()
      for(const width of widths)await record('p4g','sign-in',width)
      // Profile shares the same actual backend/auth, a new synthetic account.
      await modal.getByRole('button',{name:m['account.createAccount'],exact:true}).click()
      const id=randomUUID()
      await modal.getByLabel(m['account.displayName']).fill('QA '+locale)
      await modal.getByLabel(m['account.email']).fill(id+'@example.com');await modal.getByLabel(m['account.password']).fill('Test-only-'+id)
      const pending=page.waitForResponse(r=>r.url().endsWith('/api/auth/register')&&r.request().method()==='POST');await modal.locator('button.primary').click();expect((await pending).status()).toBe(201)
      await page.getByRole('button',{name:m['account.profile'],exact:true}).click();await expect(page.getByRole('dialog')).toBeVisible()
      for(const width of widths)await record('p4g','profile',width)
    }finally{
      writeFileSync(info.outputPath('ui-word-wrap-metrics.json'),JSON.stringify(results,null,2))
      const counts:Record<string,number>={}
      for(const r of results)for(const issue of actionable(r)){const k=issue.category+' | '+issue.word;counts[k]=(counts[k]??0)+1}
      console.log(locale,'states',results.length,'actionable break occurrences',Object.values(counts).reduce((a,b)=>a+b,0),'top',Object.entries(counts).sort((a,b)=>b[1]-a[1]).slice(0,18))
    }
  })
}

const longFull:Record<Edition,string>={p5r:'Izanagi-no-Okami Picaro',p5:'Magatsu-Izanagi Picaro',p3r:'Yamata-no-Orochi',p3:'Yamatano-Orochi','p3-fes':'Yomotsu Shikome',p3p:'Yomotsu Shikome','p2-is':'Rhadamanthus Prime','p2-ep':'Robin Goodfellow','p1-ps1':'Kamakura Gongorou','p1-psp':'Kamakura Gongorou',p4:'Izanagi-no-Okami',p4g:'Izanagi-no-Okami',p5s:"Jack-o'-Lantern"}
const longToken:Record<Edition,string>={p5r:'Hecatoncheires',p5:'Hecatoncheires',p3r:'Hecatoncheires',p3:'Principality','p3-fes':'Hecatoncheires',p3p:'Hecatoncheires','p2-is':'Rhadamanthus','p2-ep':'Stymphalides','p1-ps1':'Nyarlathotep','p1-psp':'Nyarlathotep',p4:'Principality',p4g:'Principality',p5s:'Hecatoncheires'}
// Bounded worst-case canonical names complement the representative route
// matrix, since a fixed-width row/node may wrap only its widest actual name.
for(const locale of ['ru','en','ja','ko'] as Locale[]){
  test(`${locale}: stress longest actual catalogue names and Tree labels`,async({page},info)=>{
    test.setTimeout(150_000);await page.emulateMedia({reducedMotion:'reduce'});await page.setViewportSize({width:390,height:844});await page.goto('/#/p4g/compendium');await localeTo(page,locale)
    const m=dictionaries[locale],results:Awaited<ReturnType<typeof audit>>[]=[]
    try{for(const edition of ['p5r','p5','p3r','p3','p4','p4g','p3-fes','p3p','p2-is','p2-ep','p1-ps1','p1-psp','p5s'] as Edition[]){
      const names=[longToken[edition],longFull[edition]]
      if(locale==='ja'){
        const data=await(await page.request.get('/api/games/'+edition+'/catalog')).json() as {entities:{name:string;name_ja?:string}[]}
        const longest=[...data.entities].sort((a,b)=>(b.name_ja||b.name).length-(a.name_ja||a.name).length)[0].name
        if(!names.includes(longest))names.push(longest)
      }
      for(const name of names){
        await page.goto('/#/'+edition+'/compendium');await expect(page.locator('.app')).toHaveAttribute('data-game',edition)
        const search=page.getByRole('searchbox',{name:m['catalog.search']});await search.fill(name);await expect(page.locator('.persona-row .view').first()).toBeVisible()
        for(const width of [390,517]){await page.setViewportSize({width,height:844});results.push(await audit(page,`${locale}/${edition}/stress-index/${name}/${width}`))}
        if(edition==='p5s'){
          await page.goto('/#/p5s/fusion/'+encodeURIComponent(name));await expect(page.locator('.strikers-fusion h1')).toBeVisible();await expect(page.locator('[data-strikers-recipe]').first()).toBeVisible()
          for(const width of [390,517]){await page.setViewportSize({width,height:844});results.push(await audit(page,`${locale}/${edition}/stress-fixed/${name}/${width}`))}
          continue
        }
        if(edition==='p1-ps1'||edition==='p1-psp'){
          await page.goto('/#/'+edition+'/card-fusion/'+encodeURIComponent(name));await expect(page.locator('.spell-fusion h1')).toBeVisible()
          if(name==='Kamakura Gongorou')await expect(page.getByText(m['p1.noVerifiedPairs'],{exact:true})).toBeVisible()
          else await expect(page.locator('[data-spell-recipe]').first()).toBeVisible()
          for(const width of [390,517]){await page.setViewportSize({width,height:844});results.push(await audit(page,locale+'/'+edition+'/stress-card/'+name+'/'+width))}
          continue
        }

        if(edition==='p2-is'||edition==='p2-ep'){
          await page.goto('/#/'+edition+'/summon/'+encodeURIComponent(name));await expect(page.locator('.summon-route').first()).toBeVisible();await page.locator('.summon-planner').getByRole('searchbox',{name:m['catalog.search']}).fill(name);await expect(page.locator('.summon-target').first()).toBeVisible()
          for(const width of [390,517]){await page.setViewportSize({width,height:844});results.push(await audit(page,`${locale}/${edition}/stress-summon/${name}/${width}`))}
          continue
        }
        await page.goto('/#/'+edition+'/tree/'+encodeURIComponent(name));await expect(page.locator('.vc-tree .react-flow__node[data-id="r"]')).toBeVisible();await expect(page.locator('.vc-inspector h3')).toBeVisible()
        for(const width of [390,517]){await page.setViewportSize({width,height:844});const r=await audit(page,`${locale}/${edition}/stress-tree/${name}/${width}`);results.push(r);if(r.issues.some(x=>x.category.startsWith('tree'))||(process.env.FUSION_CAPTURE&&locale==='ru'&&edition==='p3r'&&name==='Hecatoncheires'&&width===390))await page.screenshot({path:info.outputPath(`${locale}-${edition}-${name.replace(/[^\w]+/g,'-')}-${width}.png`)})}
      }
    }}finally{
      writeFileSync(info.outputPath('stress-word-wrap-metrics.json'),JSON.stringify(results,null,2))
      const real=results.flatMap(r=>r.issues.filter(x=>['catalog-row','tree-node','tree-inspector','tree-controls','summon-target','summon-content','card-content','strikers-content'].includes(x.category)).map(x=>({label:r.label,...x})))
      console.log(locale,'stress states',results.length,'row/tree issues',JSON.stringify(real.slice(0,20)))
      if(gate){for(const r of results){expect.soft(actionable(r),r.label).toEqual([]);expect.soft(r.documentWidth-r.viewport,r.label+' page overflow').toBeLessThanOrEqual(1);assertSemanticLabels(r,locale)}}
    }
  })
}





