import { expect,test,type Page } from '@playwright/test'
import { writeFileSync } from 'node:fs'
import { en,type Messages } from '../src/i18n/en'
import { ru } from '../src/i18n/ru'
import { ja } from '../src/i18n/ja'
import { ko } from '../src/i18n/ko'

type Locale='en'|'ru'|'ja'|'ko'
type Edition='p5r'|'p5'|'p3r'|'p3'|'p4'|'p4g'|'p3-fes'|'p3p'|'p2-is'|'p2-ep'|'p1-ps1'|'p1-psp'|'p5s'
type Theme='game'|'velvet'
type Entity={name:string;name_ja?:string}
const messages:Record<Locale,Messages>={en,ru,ja,ko}
const native={en:'English',ru:'Русский',ja:'日本語',ko:'한국어'}
const canonical:Record<Edition,string>={p5r:'Izanagi-no-Okami Picaro',p5:'Magatsu-Izanagi Picaro',p3r:'Yamata-no-Orochi',p3:'Yamatano-Orochi','p3-fes':'Yomotsu Shikome',p3p:'Yomotsu Shikome','p2-is':'Rhadamanthus Prime','p2-ep':'Robin Goodfellow','p1-ps1':'Kamakura Gongorou','p1-psp':'Kamakura Gongorou',p4:'Izanagi-no-Okami',p4g:'Izanagi-no-Okami',p5s:"Jack-o'-Lantern"}
const unbroken:Record<Edition,string>={p5r:'Hecatoncheires',p5:'Hecatoncheires',p3r:'Hecatoncheires',p3:'Principality','p3-fes':'Hecatoncheires',p3p:'Hecatoncheires','p2-is':'Rhadamanthus','p2-ep':'Stymphalides','p1-ps1':'Nyarlathotep','p1-psp':'Nyarlathotep',p4:'Principality',p4g:'Principality',p5s:'Hecatoncheires'}
const sizes=[517,390,1440] // 517 with 12px gutters reproduces the ~493px dossier poster.
const title=(page:Page)=>page.locator('.dossier .poster h1')
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})

// Real thirteen-edition backend; no catalogue/viewport fixtures or intercepted success.
test.beforeEach(async({context,baseURL})=>context.route(/^https?:\/\//,route=>new URL(route.request().url()).origin===new URL(baseURL!).origin?route.continue():route.abort()))
async function open(page:Page,game:Edition,entity:Entity,locale:Locale){
  await page.goto('/#/'+game+'/compendium/'+encodeURIComponent(entity.name))
  await expect(page.locator('.app')).toHaveAttribute('data-game',game)
  await expect(title(page)).toHaveText(locale==='ja'&&entity.name_ja?entity.name_ja:entity.name)
  await expect(title(page)).toBeVisible()
}
async function setLocale(page:Page,locale:Locale){
  if(locale==='en')return
  await button(page,en['common.language']).click()
  await page.getByRole('dialog',{name:en['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+native[locale]+'(?:\\s+'+locale.toUpperCase()+')?$')}).click()
  await expect(page.locator('html')).toHaveAttribute('lang',locale)
}
async function setTheme(page:Page,locale:Locale,theme:Theme){
  const m=messages[locale]
  await button(page,m['account.preferences']).click()
  const flag=page.getByLabel(m['account.velvetTheme'])
  if(theme==='velvet')await flag.check();else await flag.uncheck()
  await button(page,m['account.savePreferences']).click()
  await expect(page.locator('.app')).toHaveAttribute('data-theme',theme)
}
async function geometry(page:Page){
  // Wait for font loading and layout/ResizeObserver, not an arbitrary sleep.
  await page.evaluate(async()=>{await document.fonts.ready;await new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))})
  return page.evaluate(()=>{
    const h=document.querySelector<HTMLElement>('.dossier .poster h1')!
    const p=document.querySelector<HTMLElement>('.dossier .poster')!
    const area=h.getBoundingClientRect(),poster=p.getBoundingClientRect()
    // P5 cutout deliberately rotates the entire heading by -2deg. Recover the
    // unrotated line position using the center of each transformed glyph box;
    // clipping checks below still use the real, transformed viewport geometry.
    const transform=getComputedStyle(h).transform
    const inverse=transform==='none'?null:new DOMMatrix(transform).inverse()
    const walker=document.createTreeWalker(h,NodeFilter.SHOW_TEXT)
    type Glyph={char:string;offset:number;left:number;right:number;top:number;bottom:number;lineY:number;line:number}
    const raw:string[]=[];const glyphs:Glyph[]=[];let offset=0,node:Node|null
    const segmenter=new Intl.Segmenter('en',{granularity:'grapheme'})
    while((node=walker.nextNode())){
      const text=node.textContent??'';raw.push(text)
      for(const {segment,index} of segmenter.segment(text)){
        if(/^\s+$/u.test(segment))continue
        const range=document.createRange();range.setStart(node,index);range.setEnd(node,index+segment.length)
        const rect=range.getClientRects()[0]
        if(rect&&rect.width>0&&rect.height>0){
          const center=new DOMPoint((rect.left+rect.right)/2,(rect.top+rect.bottom)/2)
          const lineY=(inverse?inverse.transformPoint(center):center).y
          glyphs.push({char:segment,offset:offset+index,left:rect.left,right:rect.right,top:rect.top,bottom:rect.bottom,lineY,line:-1})
        }
      }
      offset+=text.length
    }
    const tops:number[]=[]
    for(const g of glyphs){let line=tops.findIndex(y=>Math.abs(y-g.lineY)<1.5);if(line===-1){line=tops.length;tops.push(g.lineY)}g.line=line}
    const text=raw.join('')
    const brokenWords=[...text.matchAll(/[\p{Script=Latin}\p{M}]+(?:['’][\p{Script=Latin}\p{M}]+)*/gu)].flatMap(match=>{
      const start=match.index!,end=start+match[0].length
      const lines=[...new Set(glyphs.filter(g=>g.offset>=start&&g.offset<end).map(g=>g.line))]
      return lines.length>1?[{word:match[0],lines}]:[]
    })
    const lines=tops.map((_,i)=>glyphs.filter(g=>g.line===i).map(g=>g.char).join(''))
    const outsidePoster=glyphs.filter(g=>g.left<poster.left-2||g.right>poster.right+2||g.top<poster.top-3||g.bottom>poster.bottom+3).map(g=>g.char)
    const outsideTitle=glyphs.filter(g=>g.left<area.left-4||g.right>area.right+4).map(g=>g.char)
    return {text,lines,brokenWords,outsidePoster,outsideTitle,glyphCount:glyphs.length,visibleGraphemeCount:[...segmenter.segment(text)].filter(x=>!/^\s+$/u.test(x.segment)).length,
      posterWidth:Math.round(poster.width*10)/10,titleWidth:Math.round(area.width*10)/10,clientWidth:h.clientWidth,scrollWidth:h.scrollWidth,fontSize:getComputedStyle(h).fontSize,
      viewport:innerWidth,documentWidth:document.documentElement.scrollWidth}
  })
}

for(const locale of ['en','ru','ja','ko'] as Locale[]){
  test(`${locale}: compact Orpheus and longest actual dossier titles fit on game and Velvet themes`,async({page},info)=>{
    test.setTimeout(150_000)
    await page.emulateMedia({reducedMotion:'reduce'})
    await page.setViewportSize({width:517,height:900})
    const data=new Map<Edition,Entity[]>()
    for(const edition of ['p5r','p5','p3r','p3','p4','p4g','p3-fes','p3p','p2-is','p2-ep','p1-ps1','p1-psp','p5s'] as Edition[]){
      const response=await page.request.get('/api/games/'+edition+'/catalog');expect(response.status()).toBe(200)
      data.set(edition,(await response.json()).entities)
    }
    const orpheus=data.get('p3r')!.find(e=>e.name==='Orpheus')!
    const cases:{edition:Edition,entity:Entity,short?:boolean}[]=[{edition:'p3r',entity:orpheus,short:true}]
    for(const edition of ['p5r','p5','p3r','p3','p4','p4g','p3-fes','p3p','p2-is','p2-ep','p1-ps1','p1-psp','p5s'] as Edition[]){
      const roster=data.get(edition)!
      const entity=roster.find(e=>e.name===canonical[edition])!
      expect(entity).toBeTruthy();expect(entity.name.length).toBe(Math.max(...roster.map(e=>e.name.length)))
      cases.push({edition,entity})
      const token=roster.find(e=>e.name===unbroken[edition])!
      expect(token).toBeTruthy();cases.push({edition,entity:token,short:locale!=='ja'})
      if(locale==='ja'){
        const longest=[...roster].sort((a,b)=>(b.name_ja||b.name).length-(a.name_ja||a.name).length)[0]
        if(!cases.some(row=>row.edition===edition&&row.entity.name===longest.name))cases.push({edition,entity:longest})
      }
    }
    await page.goto('/#/p3r/compendium/Orpheus')
    await expect(title(page)).toHaveText('Orpheus');await setLocale(page,locale)
    const samples:unknown[]=[]
    try{
      for(const theme of ['game','velvet'] as Theme[]){
        await setTheme(page,locale,theme)
        for(const row of cases){
          await open(page,row.edition,row.entity,locale)
          for(const width of sizes){
            await page.setViewportSize({width,height:width===390?844:900})
            // Measure actual fitted heading after a relayout at each viewport.
            const g=await geometry(page)
            const label=`${locale}/${theme}/${row.edition}/${row.entity.name}/${width}`
            samples.push({label,...g})
            const clipped=g.outsidePoster.length||g.outsideTitle.length||g.scrollWidth>g.clientWidth+3||g.documentWidth>g.viewport+1||g.glyphCount!==g.visibleGraphemeCount
            const fail=!!clipped||g.brokenWords.length>0||(row.short&&g.lines.length!==1)
            expect.soft(g.glyphCount,label+' rendered glyphs').toBe(g.visibleGraphemeCount)
            expect.soft(g.outsidePoster,label+' clipped by poster').toEqual([])
            expect.soft(g.outsideTitle,label+' clipped by title column').toEqual([])
            expect.soft(g.scrollWidth,label+' title overflow').toBeLessThanOrEqual(g.clientWidth+3)
            expect.soft(g.documentWidth-g.viewport,label+' page overflow').toBeLessThanOrEqual(1)
            expect.soft(g.brokenWords,label+' forced split within Latin word').toEqual([])
            if(row.short)expect.soft(g.lines,label+' unhyphenated title must remain whole').toHaveLength(1)
            if(width===517&&row.edition==='p3r'&&row.entity.name==='Orpheus'){expect.soft(g.posterWidth,label+' captured poster geometry').toBeGreaterThanOrEqual(490);expect.soft(g.posterWidth,label+' captured poster geometry').toBeLessThanOrEqual(496)}
            if(fail||(process.env.FUSION_CAPTURE&&((row.edition==='p3r'&&row.entity.name==='Orpheus'&&width!==1440)||(width===390&&theme==='velvet'&&row.entity.name===canonical[row.edition]&&(locale==='en'||locale==='ko'))||(locale==='en'&&theme==='game'&&width===1440&&row.entity.name===canonical[row.edition])))){
              const slug=row.entity.name.replace(/[^a-zA-Z0-9]+/g,'-')
              await page.screenshot({path:info.outputPath(`${locale}-${theme}-${row.edition}-${slug}-${width}${fail?'-failure':''}.png`),fullPage:width===390})
            }
          }
        }
      }
    }finally{writeFileSync(info.outputPath('title-layout-metrics.json'),JSON.stringify(samples,null,2))}
  })
}




