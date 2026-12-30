import {expect,type Page} from '@playwright/test'
import {en,type Messages} from '../src/i18n/en'
import {ru} from '../src/i18n/ru'
import {ja} from '../src/i18n/ja'
import {ko} from '../src/i18n/ko'
export type Locale='en'|'ru'|'ja'|'ko'
export type Theme='game'|'velvet'
export const dictionaries:Record<Locale,Messages>={en,ru,ja,ko}
export const native={en:'English',ru:'\u0420\u0443\u0441\u0441\u043a\u0438\u0439',ja:'\u65e5\u672c\u8a9e',ko:'\ud55c\uad6d\uc5b4'}
export const otherMarks:Record<string,string>={'p1-ps1':'ps1-grid-mark','p1-psp':'psp-album-mark','p2-is':'is-news-mark','p2-ep':'ep-archive-mark','p3':'p3-dial-mark','p3-fes':'fes-book-mark','p3p':'portable-map-mark','p3r':'reload-mark','p4':'p4-screen-mark','p4g':'golden-mark','p5s':'strikers-atlas-mark'}
export const widths=[390,517,1440]
export const dossier=(game:string,name:string)=>'/#/'+game+'/compendium/'+encodeURIComponent(name)
export const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
export async function localeTo(page:Page,from:Locale,to:Locale){if(from===to)return;await button(page,dictionaries[from]['common.language']).click();await page.getByRole('dialog',{name:dictionaries[from]['common.languageChoose']}).getByRole('button',{name:new RegExp('^'+native[to]+'(?:\\s+'+to.toUpperCase()+')?$')}).click();await expect(page.locator('html')).toHaveAttribute('lang',to)}
export async function themeTo(page:Page,locale:Locale,theme:Theme){const m=dictionaries[locale];await button(page,m['account.preferences']).click();const check=page.getByLabel(m['account.velvetTheme']);if(theme==='velvet')await check.check();else await check.uncheck();await button(page,m['account.savePreferences']).click();await expect(page.locator('.app')).toHaveAttribute('data-theme',theme)}
export async function openDossier(page:Page,game:string,name:string,locale:Locale='en',jaName?:string){await page.goto(dossier(game,name));await expect(page.locator('.app')).toHaveAttribute('data-game',game);await expect(page.locator('.dossier .poster h1')).toHaveText(locale==='ja'&&jaName?jaName:name);await expect(page.locator('.dossier .poster h1')).toBeVisible()}
export async function setWidth(page:Page,width:number){await page.setViewportSize({width,height:width===390?844:900});await page.evaluate(async()=>{await document.fonts.ready;await new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))})}
export async function probe(page:Page){return page.evaluate(()=>{
  const app=document.querySelector<HTMLElement>('.app')!,p=document.querySelector<HTMLElement>('.dossier .poster')!,h=p.querySelector<HTMLElement>('h1')!,mark=p.querySelector<HTMLElement>('.portrait.big'),r=p.getBoundingClientRect()
  const fields=['color','backgroundColor','backgroundImage','borderTopColor','borderTopWidth','borderRadius','clipPath','transform','boxShadow','fontSize','fontFamily','fontWeight','fontStyle','lineHeight','letterSpacing','position','opacity','filter','textShadow','textTransform','display','overflow'] as const
  const css=(e:Element,pseudo?:string)=>{const s=getComputedStyle(e,pseudo);return Object.fromEntries(fields.map(k=>[k,s[k]]))}
  const rect=(e:Element)=>{const t=e.getBoundingClientRect(),round=(x:number)=>Math.round(x*100)/100;return {x:round(t.left-r.left),y:round(t.top-r.top),width:round(t.width),height:round(t.height)}}
  return {game:app.dataset.game,theme:app.dataset.theme,viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,app:css(app),poster:{classes:p.className,css:css(p),before:css(p,'::before'),after:css(p,'::after'),rect:rect(p)},title:{text:h.textContent,classes:h.className,css:css(h),rect:rect(h)},mark:mark&&{classes:mark.className,css:css(mark),before:css(mark,'::before'),after:css(mark,'::after'),rect:rect(mark),svg:mark.querySelector('svg')?.getAttribute('class')??null,label:mark.querySelector(':scope > span')?.textContent??null,hidden:mark.getAttribute('aria-hidden')},level:p.querySelector('.level')?.textContent??null,hero:p.querySelector('img.hero-art')?.getAttribute('src')??null,rasters:[...p.querySelectorAll('img, .portrait > i')].map(e=>({src:e.getAttribute('src'),bg:getComputedStyle(e).backgroundImage}))}
})}