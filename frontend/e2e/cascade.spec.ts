import { expect, test, type Page } from '@playwright/test'

type Recipe = { result: string; ingredients: string[] }
type Plan = { operations: number; steps: Recipe[] }
type Sample = { revealing: boolean; depth: number; total: number; nodes: number; viewport: string }

const target = 'Satanael'
const tree = (page: Page) => page.locator('.vc-tree')
const nodes = (page: Page) => tree(page).locator('.react-flow__node')
const optimizeButton = (page: Page) => page.getByRole('button', {name:'Optimize route',exact:true})
const resultHeading = (page: Page) => page.getByRole('heading', {name:'Recommended route'})
const count = (plan: Plan) => 1 + plan.steps.reduce((sum, step) => sum + step.ingredients.length, 0)
const optimizePath = '/api/games/p5r/optimize'
const observe = (page: Page) => page.evaluate(() => {
  const box = document.querySelector('.vc-tree')!
  const state = window as Window & { fusionSamples?: Sample[] }
  const log = state.fusionSamples = [] as Sample[]
  function sample() {
    const next = {
      revealing: box.getAttribute('data-revealing') === 'true',
      depth: Number(box.getAttribute('data-reveal-depth')),
      total: Number(box.getAttribute('data-reveal-total')),
      nodes: box.querySelectorAll('.react-flow__node').length,
      viewport: (box.querySelector('.react-flow__viewport') as HTMLElement | null)?.style.transform || '',
    }
    const last = log.at(-1)
    if (!last || JSON.stringify(last) !== JSON.stringify(next)) log.push(next)
  }
  new MutationObserver(sample).observe(box, {subtree:true, childList:true,
    attributes:true, attributeFilter:['data-revealing','data-reveal-depth','data-reveal-total']})
  sample()
})

const samples = (page: Page) => page.evaluate(() => (window as Window & { fusionSamples: Sample[] }).fusionSamples)

test.beforeEach(async ({context, baseURL}) => {
  await context.route(/^https?:\/\//, route =>
    new URL(route.request().url()).origin === new URL(baseURL!).origin ? route.continue() : route.abort())
})

async function open(page: Page) {
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/#/p5r/tree/' + target)
  // This fixture tests the legacy all-valid deep route, including required
  // special fusions with equal-level inputs. Progression gets its own E2Es.
  await page.getByRole('combobox',{name:'Recipe policy'}).selectOption('classic')
  await expect(page.getByRole('heading',{name:'Fusion tree'})).toBeVisible()
  await expect(optimizeButton(page)).toBeEnabled()
  await expect(page.getByRole('heading',{name:/^Recipes \(/})).toBeVisible()
}
async function calculate(page: Page): Promise<Plan> {
  const result = page.waitForResponse(r => r.url().endsWith(optimizePath) && r.request().method() === 'POST')
  await optimizeButton(page).click()
  const response = await result
  expect(response.status()).toBe(200)
  const plan: Plan = await response.json()
  // The target exercises multi-depth, repeated-result recipes rather than a toy one-hop route.
  expect(plan.operations).toBeGreaterThan(3)
  return plan
}

test('real optimized route reveals multiple depths and keeps every ingredient occurrence', async ({page},info) => {
  await page.emulateMedia({reducedMotion:'no-preference'})
  await open(page)
  await observe(page)
  const plan = await calculate(page)
  await expect(tree(page)).toHaveAttribute('data-revealing','true')
  if (process.env.FUSION_CAPTURE) await page.screenshot({path:info.outputPath('desktop-cascade-reveal.png')})
  await expect(resultHeading(page)).toBeVisible()
  await expect(tree(page)).not.toHaveAttribute('data-revealing','true',{timeout:10_000})
  await expect(nodes(page)).toHaveCount(count(plan))
  const stages = (await samples(page)).filter(sample => sample.revealing)
  expect(new Set(stages.map(sample => sample.depth)).size).toBeGreaterThan(2)
  expect(stages.some(sample => sample.nodes > 1 && sample.nodes < count(plan))).toBe(true)
  expect(stages.at(-1)?.depth).toBe(stages.at(-1)?.total)
  // The initial viewport fit may last 210ms; later layers must not move it again.
  expect(new Set(stages.filter(stage => stage.depth >= 2).map(stage => stage.viewport)).size).toBe(1)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path:info.outputPath('desktop-cascade-final.png')})
})

test('reduced motion presents the complete optimized route without a cascade', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await open(page)
  await observe(page)
  const plan = await calculate(page)
  await expect(resultHeading(page)).toBeVisible()
  await expect(nodes(page)).toHaveCount(count(plan))
  expect((await samples(page)).some(sample => sample.revealing)).toBe(false)
})

test('reset interrupts an active cascade and old stages never return', async ({page}) => {
  await page.emulateMedia({reducedMotion:'no-preference'})
  await open(page)
  const before = await nodes(page).count()
  const plan = await calculate(page)
  expect(before).toBeLessThan(count(plan))
  await expect(tree(page)).toHaveAttribute('data-revealing','true')
  await page.getByRole('button',{name:'Reset',exact:true}).click()
  await expect(tree(page)).not.toHaveAttribute('data-revealing','true')
  await expect(resultHeading(page)).not.toBeVisible()
  await expect(nodes(page)).toHaveCount(before)
  // Check stability through the whole documented maximum animation budget;
  // an old timeout would otherwise resurrect branches after reset.
  await page.waitForTimeout(1700)
  await expect(nodes(page)).toHaveCount(before)
  await expect(resultHeading(page)).not.toBeVisible()
})

test('changing targets discards an optimizer response that arrives late', async ({page}) => {
  await open(page)
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  let signal!: () => void
  const waiting = new Promise<void>(resolve => { signal = resolve })
  await page.route('**/api/games/p5r/optimize', async route => {
    const response = await route.fetch()
    signal()
    await gate
    await route.fulfill({response})
  })
  try {
    await optimizeButton(page).click()
    await waiting
    await page.getByLabel('Target Persona').selectOption('Alice')
    await expect(page.getByRole('heading',{name:'Alice',exact:true})).toBeVisible()
    await expect(page.getByRole('heading',{name:/^Recipes \(/})).toBeVisible()
    const before = await nodes(page).count()
    release()
    await page.waitForTimeout(1700)
    await expect(nodes(page)).toHaveCount(before)
    await expect(resultHeading(page)).not.toBeVisible()
    await expect(tree(page)).not.toHaveAttribute('data-revealing','true')
    await expect(page.getByRole('heading',{name:'Alice',exact:true})).toBeVisible()
  } finally { release() }
})

test('mobile optimized tree completes without horizontal page overflow', async ({page},info) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await open(page)
  await page.setViewportSize({width:390,height:844})
  const plan = await calculate(page)
  await expect(nodes(page)).toHaveCount(count(plan))
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path:info.outputPath('phone-cascade-final.png')})
})

test('collapsing the root stops an active reveal and leaves the branch collapsed', async ({page}) => {
  await page.emulateMedia({reducedMotion:'no-preference'})
  await open(page)
  const plan = await calculate(page)
  expect(plan.operations).toBeGreaterThan(3)
  await expect(tree(page)).toHaveAttribute('data-revealing','true')
  await page.getByRole('button',{name:'Collapse '+target,exact:true}).click()
  await expect(tree(page)).not.toHaveAttribute('data-revealing','true')
  await expect(nodes(page)).toHaveCount(1)
  await page.waitForTimeout(1700)
  await expect(nodes(page)).toHaveCount(1)
  const expand = page.getByRole('button',{name:'Expand '+target,exact:true})
  await expect(expand).toBeVisible()
  await expand.click()
  const rootRecipe = plan.steps.find(step => step.result===target)!
  expect(rootRecipe.ingredients).toHaveLength(6)
  await expect(nodes(page)).toHaveCount(1+rootRecipe.ingredients.length)
  await expect(page.getByRole('button',{name:'Collapse '+target,exact:true})).toHaveAttribute('aria-expanded','true')
})

test('desktop Fit all reaches every branch of a large optimized tree', async ({page},info) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await open(page)
  const plan = await calculate(page)
  await expect(nodes(page)).toHaveCount(count(plan))
  await page.getByRole('button',{name:'Fit all branches',exact:true}).click()
  await expect.poll(() => page.evaluate(() => {
    const canvas = document.querySelector('.vc-canvas')!.getBoundingClientRect()
    return Array.from(document.querySelectorAll('.vc-canvas .react-flow__node')).every(node => {
      const area = node.getBoundingClientRect()
      return area.left >= canvas.left - 4 && area.right <= canvas.right + 4
        && area.top >= canvas.top - 4 && area.bottom <= canvas.bottom + 4
    })
  })).toBe(true)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path:info.outputPath('desktop-cascade-fit-all.png')})
})
