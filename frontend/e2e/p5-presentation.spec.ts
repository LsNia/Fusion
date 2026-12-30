import { expect, test } from '@playwright/test'


 // Both editions now come from the real migrated, disposable API; no browser
 // route fabricates availability, catalogues or recipes.
test('published P5 renders its actual edition-specific theme and catalogue', async ({page,context,baseURL},info) => {
  await context.route(/^https?:\/\//, route =>
    new URL(route.request().url()).origin === new URL(baseURL!).origin ? route.continue() : route.abort())
  const games=await(await page.request.get('/api/games')).json()
  expect(games.find((g:{id:string})=>g.id==='p5').available).toBe(true)
  const response=await page.request.get('/api/games/p5/catalog')
  expect(response.status()).toBe(200)
  const catalog=await response.json()
  expect(catalog.entities).toHaveLength(210)
  const alice=catalog.entities.find((e:{name:string})=>e.name==='Alice')
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/compendium/Alice')
  const detail = page.getByRole('article',{name:'Alice details'})
  const poster = detail.locator('.poster')
  await expect(poster.locator('.level')).toHaveText('Lv. 83')
  await page.getByRole('button',{name:'Choose game',exact:true}).click()
  await page.getByRole('dialog',{name:'Choose game'}).getByRole('button',{name:'Persona 5 Available',exact:true}).click()
  await page.getByRole('searchbox',{name:'Search Personas'}).fill('Alice')
  await page.getByRole('button',{name:'View Alice',exact:true}).click()
  await expect(page.locator('.app')).toHaveAttribute('data-game','p5')
  await expect(poster.locator('.level')).toHaveText('Lv. 79')
  await expect(detail.locator('.japanese')).toHaveText(alice.name_ja)
  await expect(detail.locator('.trait-strip').getByText('Trait',{exact:true})).toHaveCount(0)
  await expect(poster).toHaveCSS('background-color','rgb(250, 248, 239)')
  const chosen = page.locator('.persona-row.chosen')
  async function chosenContrast() {
    return chosen.evaluate(row => {
      const title = row.querySelector('.row-name strong')!
      const luminance = (color: string) => {
        const channels = color.match(/\d+(?:\.\d+)?/g)!.slice(0,3).map(Number)
        const linear = channels.map(channel => {
          const s = channel / 255
          return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4
        })
        return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]
      }
      const a = luminance(getComputedStyle(title).color)
      const b = luminance(getComputedStyle(row).backgroundColor)
      return (Math.max(a,b)+.05) / (Math.min(a,b)+.05)
    })
  }
  await expect.poll(chosenContrast).toBeGreaterThanOrEqual(4.5)
  await chosen.getByRole('button',{name:'View Alice',exact:true}).focus()
  await expect.poll(chosenContrast).toBeGreaterThanOrEqual(4.5)
  if (process.env.FUSION_CAPTURE) {
    await page.screenshot({path:info.outputPath('desktop-p5-actual.png')})
    await page.setViewportSize({width:390,height:844})
    await page.screenshot({path:info.outputPath('phone-p5-actual.png')})
    await page.setViewportSize({width:1440,height:900})
  }
  const main = page.getByRole('navigation',{name:'Main'})
  await main.getByRole('button',{name:'Fusion',exact:true}).click()
  await expect(page.getByText('Persona 5 · All edition DLC included; unlock conditions assumed met.',{exact:true})).toBeVisible()
  await main.getByRole('button',{name:'Fusion Tree',exact:true}).click()
  await expect(page.locator('.vc-note')).toContainText('Persona 5 · Base-level recipes. All edition DLC included; unlock conditions assumed met.')
  await main.getByRole('button',{name:'Compendium',exact:true}).click()
  await page.getByRole('searchbox',{name:'Search Personas'}).fill('Alice')
  await page.getByRole('button',{name:'View Alice',exact:true}).click()
  await page.getByRole('button',{name:'Preferences',exact:true}).click()
  await page.getByLabel('Velvet Room theme').check()
  await page.getByRole('button',{name:'Save preferences',exact:true}).click()
  await expect(page.locator('.app')).toHaveAttribute('data-theme','velvet')
  await expect(poster).not.toHaveCSS('background-color','rgb(250, 248, 239)')
  // The published API remains real even after changing the local theme.
  expect((await page.request.get('/api/games/p5/catalog')).status()).toBe(200)
})
