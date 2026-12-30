import { expect, test, type Page } from '@playwright/test'

const button = (page: Page, name: string) => page.getByRole('button',{name,exact:true})
const nodes = (page: Page) => page.locator('.vc-tree .react-flow__node')
const inspector = (page: Page) => page.getByRole('complementary',{name:'Route details'})
const recipe = (page: Page, a: string, b: string) => inspector(page).getByRole('button',{
  name:new RegExp(a+'.*'+b+'|'+b+'.*'+a)
})

test.beforeEach(async ({context,baseURL}) => {
  await context.route(/^https?:\/\//, route =>
    new URL(route.request().url()).origin === new URL(baseURL!).origin ? route.continue() : route.abort())
})

async function openMaria(page: Page) {
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/tree/Maria')
  // Switching policy can preserve an eligible prior selection. Deliberately
  // select the original pair to isolate the original classic ancestor guard.
  await page.getByRole('combobox',{name:'Recipe policy'}).selectOption('classic')
  const original=recipe(page,'Baal','Futsunushi')
  await expect(original).toBeEnabled()
  await original.click()
  await expect(button(page,'Expand Baal')).toBeVisible()
  await expect(button(page,'Expand Futsunushi')).toBeVisible()
}
async function inspectCybele(page: Page) {
  await button(page,'Expand Futsunushi').click()
  await button(page,'Expand Cybele').click()
  await expect(inspector(page).getByRole('heading',{name:'Cybele',exact:true})).toBeVisible()
}

test('Maria manual branch disables its ancestor-looping recipe and defaults to a real alternative', async ({page},info) => {
  await openMaria(page)
  await inspectCybele(page)
  const cyclic = recipe(page,'King Frost','Maria')
  await expect(cyclic).toBeDisabled()
  await expect(cyclic).toContainText('Would require Maria earlier in this branch')
  await expect(cyclic).not.toHaveAttribute('aria-pressed','true')
  const alternative = recipe(page,'Macabre','Alilat')
  await expect(alternative).toBeEnabled()
  await expect(alternative).toHaveAttribute('aria-pressed','true')
  await expect(button(page,'Open Macabre')).toBeVisible()
  await expect(button(page,'Open Alilat')).toBeVisible()
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await expect(button(page,'Open Maria')).toHaveCount(1)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path:info.outputPath('maria-acyclic-alternative.png')})
})

test('the same ingredient can still occur in distinct sibling branches', async ({page}) => {
  await openMaria(page)
  await button(page,'Expand Baal').click()
  const left = recipe(page,'Queen Mab','Metatron')
  await expect(left).toBeEnabled()
  await left.click()
  await expect(button(page,'Open Metatron')).toHaveCount(1)
  await button(page,'Expand Futsunushi').click()
  const right = recipe(page,'Fafnir','Metatron')
  await expect(right).toBeEnabled()
  await right.click()
  await expect(button(page,'Open Metatron')).toHaveCount(2)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  const ids = await nodes(page).filter({has:button(page,'Open Metatron')}).evaluateAll(
    rows=>rows.map(row=>row.getAttribute('data-id')))
  expect(new Set(ids).size).toBe(2)
})

test('Maria optimize, reset and target switch keep a valid acyclic tree', async ({page}) => {
  await openMaria(page)
  await inspectCybele(page)
  const requested = page.waitForResponse(r=>r.url().endsWith('/api/games/p5r/optimize') && r.request().method()==='POST')
  await button(page,'Optimize route').click()
  const response = await requested
  expect(response.status()).toBe(200)
  const plan: {steps:{result:string;ingredients:string[]}[]} = await response.json()
  expect(plan.steps.at(-1)?.result).toBe('Maria')
  await expect(page.getByRole('heading',{name:'Recommended route'})).toBeVisible()
  await expect(nodes(page)).toHaveCount(1+plan.steps.reduce((sum,step)=>sum+step.ingredients.length,0))
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await expect(button(page,'Open Maria')).toHaveCount(1)
  await button(page,'Reset').click()
  await expect(button(page,'Expand Baal')).toBeVisible()
  await expect(button(page,'Expand Futsunushi')).toBeVisible()
  await expect(nodes(page)).toHaveCount(3)
  await page.getByLabel('Target Persona').selectOption('Alice')
  await expect(inspector(page).getByRole('heading',{name:'Alice',exact:true})).toBeVisible()
  await expect(button(page,'Open Maria')).toHaveCount(0)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
})

test('a different depth-four non-root ancestor collision is local, not a global recipe ban', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/tree/Alice')
  // Isolate the original ancestor guard in the explicit classic policy.
  await page.getByRole('combobox',{name:'Recipe policy'}).selectOption('classic')
  for (const name of ['Belial','Forneus','Black Ooze','Orpheus Picaro']) {
    await button(page,'Expand '+name).click()
  }
  await expect(inspector(page).getByRole('heading',{name:'Orpheus Picaro',exact:true})).toBeVisible()
  const blocked = recipe(page,'Black Ooze','Anubis')
  await expect(blocked).toBeDisabled()
  await expect(blocked).toContainText('Would require Black Ooze earlier in this branch')
  const alternative = recipe(page,'Flauros','Mitra')
  await expect(alternative).toBeEnabled()
  await expect(alternative).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)

  // The calculator and global reverse index must retain a real recipe that
  // is valid when Orpheus Picaro is the root with no Black Ooze ancestor.
  const global = await page.request.get('/api/games/p5r/recipes?target=Orpheus%20Picaro')
  expect(global.status()).toBe(200)
  expect(await global.json()).toContainEqual(expect.objectContaining({
    result:'Orpheus Picaro',ingredients:expect.arrayContaining(['Black Ooze','Anubis'])
  }))
  const fuse = await page.request.post('/api/games/p5r/fuse',{
    headers:{'X-Velvet':'1'},data:{ingredients:['Black Ooze','Anubis']}
  })
  expect(fuse.status()).toBe(200)
  expect(await fuse.json()).toMatchObject({result:'Orpheus Picaro'})
  await page.getByLabel('Target Persona').selectOption('Orpheus Picaro')
  // A new unsaved tree defaults to progression. Classic is explicit.
  await page.getByRole('combobox',{name:'Recipe policy'}).selectOption('classic')
  await expect(recipe(page,'Black Ooze','Anubis')).toBeEnabled()
  await recipe(page,'Black Ooze','Anubis').click()
  await expect(recipe(page,'Black Ooze','Anubis')).toBeEnabled()
  await expect(recipe(page,'Black Ooze','Anubis')).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
})

test('an available ancestor can only be a terminal leaf; removing it prunes the circular recipe', async ({page}) => {
  await openMaria(page)
  await button(page,'Available (0)').click()
  const modal = page.getByRole('dialog',{name:'Available ingredients'})
  await modal.getByRole('searchbox',{name:'Find ingredients'}).fill('Maria')
  await modal.getByRole('checkbox',{name:/^Maria/}).check()
  await modal.getByRole('button',{name:'Use selection (1)',exact:true}).click()
  await inspectCybele(page)
  const supplied = recipe(page,'King Frost','Maria')
  await expect(supplied).toBeEnabled()
  await supplied.click()
  await expect(supplied).toHaveAttribute('aria-pressed','true')
  await expect(button(page,'Open Maria')).toHaveCount(2)
  const leaf = page.locator('.vc-node').filter({hasText:'Available from inventory'})
  await expect(leaf).toContainText('Owned')
  await expect(leaf.getByRole('button',{name:'Open Maria',exact:true})).toBeVisible()
  await expect(leaf.getByRole('button',{name:/Expand|Collapse|Show recipes/})).toHaveCount(0)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await button(page,'Available (1)').click()
  await modal.getByRole('button',{name:'Clear',exact:true}).click()
  await modal.getByRole('button',{name:'Use selection (0)',exact:true}).click()
  await expect(button(page,'Open Maria')).toHaveCount(1)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await button(page,'Show recipes for Cybele').click()
  await expect(recipe(page,'King Frost','Maria')).toBeDisabled()
  await expect(recipe(page,'Macabre','Alilat')).toHaveAttribute('aria-pressed','true')
})

test('all blocked recipes leave a terminal unresolved branch and explain the next action', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/tree/Obariyon')
  // Isolate the original ancestor guard in the explicit classic policy.
  await page.getByRole('combobox',{name:'Recipe policy'}).selectOption('classic')
  await button(page,'Expand Kelpie').click()
  await button(page,'Expand Arsène').click()
  await expect(inspector(page).getByRole('heading',{name:'Arsène',exact:true})).toBeVisible()
  await expect(inspector(page).getByRole('heading',{name:'Recipes (0/5 usable)',exact:true})).toBeVisible()
  await expect(inspector(page).getByText('No cycle-free recipe for this branch. Choose a different earlier recipe or Optimize route.')).toBeVisible()
  const choices = inspector(page).locator('.vc-recipes').getByRole('button')
  await expect(choices).toHaveCount(5)
  for(const choice of await choices.all()) {
    await expect(choice).toBeDisabled()
    await expect(choice).toContainText('Would require Obariyon earlier in this branch.')
    await expect(choice).not.toHaveAttribute('aria-pressed','true')
  }
  await expect(button(page,'Expand Arsène')).toHaveAttribute('aria-expanded','false')
  await expect(nodes(page)).toHaveCount(5)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
  await expect(button(page,'Optimize route')).toBeEnabled()
  await button(page,'Show recipes for Kelpie').click()
  const upstream = recipe(page,'Mandrake','Bicorn')
  await expect(upstream).toBeEnabled()
  await upstream.click()
  await expect(button(page,'Open Arsène')).toHaveCount(0)
  await expect(page.locator('.vc-node.loop')).toHaveCount(0)
})
