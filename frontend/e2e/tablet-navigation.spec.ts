import {expect,test} from '@playwright/test'
for(const locale of ['en','ru','ja','ko']) test('tablet header fits '+locale,async({page})=>{
 await page.addInitScript(l=>{localStorage.setItem('velvet-locale',l);localStorage.setItem('velvet-visit-warning-optout','1')},locale)
 await page.setViewportSize({width:768,height:900})
 await page.goto('/#/p5/compendium/Ars%C3%A8ne')
 await expect(page.locator('.poster h1')).toBeVisible()
 await expect(page.locator('.masthead nav .nav-item')).not.toHaveCount(0)
 for(const width of [650,651,700,768,880,881,1024]){
  await page.setViewportSize({width,height:900})
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),{message:locale+' header at '+width}).toBeLessThanOrEqual(1)
  await expect.poll(()=>page.locator('.masthead nav').evaluate(nav=>Array.from(nav.querySelectorAll('button')).every(b=>b.getBoundingClientRect().right<=innerWidth+1&&b.getBoundingClientRect().left>=0)),{message:locale+' buttons at '+width}).toBe(true)
 }
})
