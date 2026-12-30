import { expect, test, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test.beforeEach(async ({ context, baseURL }) => {
  // Do not load analytics, assets or data from outside the test system.
  await context.route(/^https?:\/\//, route =>
    new URL(route.request().url()).origin === new URL(baseURL!).origin
      ? route.continue()
      : route.abort())
})

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
async function open(page: Page) {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Persona Index' })).toBeVisible()
}
async function account(page: Page, name: string, email: string, password: string) {
  await button(page, 'Sign in').click()
  const modal = page.getByRole('dialog')
  if (name) {
    await modal.getByRole('button', { name: 'Create account' }).click()
    await modal.getByLabel('Display name').fill(name)
  }
  await modal.getByLabel('Email').fill(email)
  await modal.getByLabel('Password').fill(password)
  await modal.locator('button[type="submit"],button:not([type])').filter({ hasText: name ? 'Create account' : 'Sign in' }).first().click()
  await expect(button(page, 'Profile')).toBeVisible()
}
async function logout(page: Page) {
  await button(page, 'Profile').click()
  await button(page, 'Sign out').click()
  await expect(button(page, 'Sign in')).toBeVisible()
}

test('catalog search, Royal fusion, tree and build planner use the real API', async ({ page }, info) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await open(page)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path: info.outputPath('desktop-catalog.png')})
  await page.getByRole('searchbox', { name: 'Search Personas' }).fill('Alice')
  await button(page, 'View Alice').click()
  await expect(page.getByRole('article', {name:'Alice details'})).toBeVisible()
  await page.getByRole('navigation', {name:'Main'}).getByRole('button', {name:'Fusion',exact:true}).click()
  await expect(page.getByRole('heading', {name:'Fusion calculator'})).toBeVisible()
  // Alice has one prescribed recipe. Names are edition specific, not guessed from a formula.
  const recipe = page.getByRole('button', {name:/Belial.*Nebiros|Nebiros.*Belial/})
  await recipe.click()
  await button(page, 'Calculate fusion').click()
  await expect(page.getByRole('heading', {name:'special fusion',exact:true})).toBeVisible()
  await expect(page.locator('.outcome')).toContainText('Alice')
  await button(page, 'Open fusion tree').click()
  await button(page, 'Optimize route').click()
  await expect(page.getByRole('heading', {name:'Recommended route'})).toBeVisible()
  await button(page, 'Build Planner').click()
  await expect(page.getByRole('heading', {name:'Available skills'})).toBeVisible()
})

test('an owned Persona survives reload and sign-in; a second user starts empty', async ({ page }) => {
  const id = randomUUID()
  const email = 'first-' + id + '@example.com'
  const password = 'Test-only-' + id
  await open(page)
  await account(page, 'First test user', email, password)
  const owned = button(page, 'Owned Alice')
  await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  await owned.click()
  await expect(owned).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  await expect(owned).toHaveAttribute('aria-pressed', 'true')
  await logout(page)
  await account(page, 'Second test user', 'second-' + id + '@example.com', password)
  await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  await expect(owned).toHaveAttribute('aria-pressed', 'false')
  await logout(page)
  await account(page, '', email, password)
  await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  await expect(owned).toHaveAttribute('aria-pressed', 'true')
})

test('mobile navigation and the game chooser fit a narrow viewport', async ({page}, info) => {
  await page.setViewportSize({width:390,height:844})
  await open(page)
  await expect(button(page,'Choose game')).toBeVisible()
  await button(page,'Choose game').click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  const nav = page.getByRole('navigation',{name:'Main'})
  await nav.getByRole('button',{name:'Collection',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Collection',exact:true})).toBeVisible()
  await expect(page.getByRole('progressbar',{name:'Collection progress'})).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(1)
  if (process.env.FUSION_CAPTURE) await page.screenshot({path: info.outputPath('phone-collection.png')})
})

test('logout and the next account propagate across tabs before normal collection editing', async ({page, context}) => {
  const id = randomUUID()
  const password = 'Test-only-' + id
  await open(page)
  await account(page, 'Account A', 'a-' + id + '@example.com', password)
  const other = await context.newPage()
  await open(other)
  await expect(button(other, 'Profile')).toHaveText('Account A')
  await other.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  const owned = button(other, 'Owned Alice')
  await owned.click()
  await expect(owned).toHaveAttribute('aria-pressed', 'true')
  await logout(page)
  await expect(button(other, 'Sign in')).toBeVisible()
  await expect(owned).toHaveAttribute('aria-pressed', 'false')
  await account(page, 'Account B', 'b-' + id + '@example.com', password)
  await expect(button(other, 'Profile')).toHaveText('Account B')
  await expect(owned).toHaveAttribute('aria-pressed', 'false')
})

test('an account-change precondition rejects an in-flight edit without retrying it', async ({page}) => {
  const id = randomUUID()
  await open(page)
  await account(page, 'Race test', id + '@example.com', 'Test-only-' + id)
  const profile = await (await page.request.get('/api/me')).json()
  const attempts: (string | undefined)[] = []
  // Model the transient 412 response without modifying either user's records.
  await page.route('**/api/records', async route => {
    if (route.request().method() !== 'POST') return route.fallback()
    attempts.push(route.request().headers()['x-velvet-expected-user'])
    return route.fulfill({status:412, json:{detail:'The signed-in account has changed.'}})
  })
  await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
  const owned = button(page, 'Owned Alice')
  const reconciled = page.waitForResponse(r => r.url().endsWith('/api/records') && r.request().method() === 'GET')
  await owned.click()
  await reconciled
  await expect(owned).toHaveAttribute('aria-pressed', 'false')
  expect(attempts).toEqual([profile.id])
  expect(await (await page.request.get('/api/records')).json()).toEqual([])
})

test('a saved skill build and tree plan reopen from the library', async ({page}) => {
  const id = randomUUID()
  await open(page)
  await account(page, 'Planner tester', id + '@example.com', 'Test-only-' + id)
  await button(page, 'Build Planner').click()
  await page.getByLabel('Build name').fill('Regression build')
  await button(page, 'Save build').click()
  await expect(button(page, 'Update build')).toBeVisible()
  await button(page, 'Fusion Tree').click()
  await button(page, 'Save plan').click()
  await page.getByRole('dialog').getByLabel('Plan name').fill('Regression plan')
  await page.getByRole('dialog').getByRole('button', {name:'Save plan',exact:true}).click()
  await expect(page.locator('.snapshot')).toContainText('Regression plan')
  await button(page, 'Saved plans').click()
  await page.getByRole('dialog').getByRole('button', {name:/^Regression build/}).click()
  await expect(page.getByLabel('Build name')).toHaveValue('Regression build')
  await page.reload()
  await expect(button(page, 'Update build')).toBeVisible()
})

for (const transient of [true, false]) {
  test(transient ? 'temporary refresh failure preserves the profile and does not retry the edit' :
    'a successful rotation preserves the expected account on the retried edit', async ({page}) => {
    const id = randomUUID()
    await open(page)
    await account(page, 'Session tester', id + '@example.com', 'Test-only-' + id)
    const profile = await (await page.request.get('/api/me')).json()
    const editOwners: (string | undefined)[] = []
    const refreshOwners: (string | undefined)[] = []
    await page.route('**/api/records', async route => {
      if (route.request().method() !== 'POST') return route.fallback()
      editOwners.push(route.request().headers()['x-velvet-expected-user'])
      if (editOwners.length === 1) return route.fulfill({status:401, json:{detail:'Access expired.'}})
      return route.fallback()
    })
    await page.route('**/api/auth/refresh', route => {
      refreshOwners.push(route.request().headers()['x-velvet-expected-user'])
      if (transient) return route.fulfill({status:503, json:{detail:'Temporarily unavailable.'}})
      return route.fallback()
    })
    await page.getByRole('searchbox', {name:'Search Personas'}).fill('Alice')
    const owned = button(page, 'Owned Alice')
    await owned.click()
    if (transient) {
      // The response contains an unlisted test detail; never echo raw server
      // strings. Status and no-retry behavior remain exactly as before.
      await expect(page.getByText('Could not reach the server. Try again.')).toBeVisible()
      await expect(page.getByText('Temporarily unavailable.',{exact:true})).toHaveCount(0)
      await expect(owned).toHaveAttribute('aria-pressed', 'false')
    } else {
      await expect(owned).toHaveAttribute('aria-pressed', 'true')
    }
    await expect(button(page, 'Profile')).toHaveText('Session tester')
    expect(refreshOwners).toEqual([profile.id])
    expect(editOwners).toEqual(transient ? [profile.id] : [profile.id, profile.id])
  })
}

test('a late successful build save never steals a newer navigation', async ({page}) => {
  const id = randomUUID()
  await open(page)
  await account(page, 'Navigation tester', id + '@example.com', 'Test-only-' + id)
  await button(page, 'Build Planner').click()
  await page.getByLabel('Build name').fill('Delayed save')
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  let signal!: (status: number) => void
  const waiting = new Promise<number>(resolve => { signal = resolve })
  await page.route('**/api/records', async route => {
    if (route.request().method() !== 'POST') return route.fallback()
    const result = await route.fetch()
    signal(result.status())
    await gate
    await route.fulfill({response:result})
  })
  try {
    await button(page, 'Save build').click()
    expect(await waiting).toBe(201)
    await page.getByRole('navigation',{name:'Main'}).getByRole('button',{name:'Compendium',exact:true}).click()
    await expect(page.getByRole('heading',{name:'Persona Index'})).toBeVisible()
    const response = page.waitForResponse(r => r.url().endsWith('/api/records') && r.request().method()==='POST')
    release()
    await response
    // Allow the resumed save callback and any navigation effect to settle.
    await page.waitForTimeout(500)
    await expect(page).toHaveURL(/#\/p5r\/compendium$/)
    await expect(page.getByRole('heading',{name:'Persona Index'})).toBeVisible()
    const records = await (await page.request.get('/api/records')).json()
    expect(records).toContainEqual(expect.objectContaining({game:'p5r',kind:'build',title:'Delayed save'}))
  } finally { release() }
})
