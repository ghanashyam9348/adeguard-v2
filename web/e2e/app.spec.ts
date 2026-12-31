import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const PASSWORD = 'correct horse battery' // matches backend/tests/api_support.py

async function register(page: Page) {
  await page.goto('/login')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.getByLabel('Email').fill(`${crypto.randomUUID()}@example.com`)
  await page.getByLabel(/Password/).fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Check a report' })).toBeVisible()
}

test.beforeEach(({ page }) => {
  page.on('pageerror', (error) => {
    throw error
  })
})

test('a visitor filters reports and shares the link', async ({ page, context }) => {
  await page.goto('/reports')
  await expect(page.getByText('5 reports')).toBeVisible()
  await page.getByLabel('Words in the description').fill('rash')
  await expect(page.getByText('2 reports')).toBeVisible()
  await page.getByLabel('Seriousness').selectOption('Serious')
  await expect(page.getByText('1 report', { exact: true })).toBeVisible()

  const copy = await context.newPage()
  await copy.goto(page.url())
  await expect(copy.getByRole('link', { name: '#4' })).toBeVisible()
  await expect(copy.getByLabel('Words in the description')).toHaveValue('rash')

  await page.goBack()
  await expect(page.getByText('2 reports')).toBeVisible()
  await page.getByRole('button', { name: 'Clear filters' }).click()
  await expect(page.getByText('5 reports')).toBeVisible()
  await expect(page.getByLabel('Words in the description')).toHaveValue('')
})

test('from a signal to the reports behind it', async ({ page }) => {
  await page.goto('/signals')
  await page.getByRole('link', { name: 'Rash' }).click()
  await expect(page.getByText('The checks it passed')).toBeVisible()
  await page.getByRole('link', { name: /Read these/ }).click()
  await expect(page.getByText('2 reports')).toBeVisible()
})

test('help links open the right part of the guide', async ({ page }) => {
  const section = page.getByRole('heading', { name: 'Reading safety signals' })
  await page.goto('/signals')
  await page.getByRole('link', { name: 'How to read this' }).click()
  await expect(section).toBeInViewport()
  await page.goto('/')
  await page.goto('/guide#signals')
  await expect(section).toBeInViewport()
})

test('from a group to its reports', async ({ page }) => {
  await page.goto('/groups')
  await page.getByLabel('Find a symptom or vaccine').fill('fever') // coded as "Pyrexia"
  await page.getByRole('link', { name: 'Rash, fever' }).click()
  await expect(page.getByRole('heading', { name: 'Typical reports' })).toBeVisible()
  await page.getByRole('link', { name: 'Read all 2 reports' }).click()
  await expect(page.getByText('2 reports', { exact: true })).toBeVisible()
  await expect(page.getByText('Report group: Rash, fever')).toBeVisible()
})

test('from the map to a group', async ({ page }) => {
  await page.goto('/groups?view=map')
  const label = page.locator('main span', { hasText: /^Rash$/ })
  const box = await label.boundingBox()
  if (!box) throw new Error('the group has no label')
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
  await page.getByRole('link', { name: 'Open this group' }).click()
  await expect(page.getByRole('heading', { name: 'Rash, fever' })).toBeVisible()
})

test('signing in returns to the page, and the session survives a reload', async ({ page }) => {
  await page.goto('/batches')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await page.getByLabel('Email').fill('admin@example.com')
  await page.getByLabel('Password').fill('wrong password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Wrong email or password')).toBeVisible()
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Check many reports' })).toBeVisible()

  await page.reload()
  await page.getByRole('link', { name: 'Accounts' }).click()
  await expect(page.getByText('(you)')).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
  await page.goto('/analyze')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
})

test('analyzing text, then deleting it', async ({ page }) => {
  await register(page)
  await page.getByLabel('What happened?').fill('Fever \u{1F600} then hospital <b>bold</b>')
  await page.getByRole('button', { name: 'Check this report' }).click()
  await expect(page.getByText('This may be a serious event')).toBeVisible()
  await expect(page.locator('main mark')).toContainText('Fever')
  await expect(page.getByText('<b>bold</b>')).toBeVisible() // shown as text, not run as markup

  page.on('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByText('Reports you check will appear here')).toBeVisible()
})

test('a batch is processed while its page is open', async ({ page }) => {
  await register(page)
  await page.goto('/batches')
  await page
    .getByRole('textbox', { name: 'Reports' })
    .fill('Went to hospital\n\nThis will explode\n\nSore arm for a day')
  await page.getByRole('button', { name: 'Check 3 reports' }).click()
  await expect(page.getByText('3 of 3 processed, 1 failed')).toBeVisible()
  await expect(page.getByRole('row').nth(1)).toContainText('Went to hospital')
})

test('exporting the filtered reports', async ({ page }) => {
  await register(page)
  await page.goto('/reports?vax_type=FLU3')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export CSV' }).click()
  expect((await download).suggestedFilename()).toBe('vaers-reports.csv')
})

for (const theme of ['light', 'dark'] as const) {
  test(`accessibility, ${theme}`, async ({ page }) => {
    test.slow()
    await page.emulateMedia({ colorScheme: theme })
    await register(page)
    const paths = ['/', '/reports?q=rash', '/reports/4', '/signals', '/signals/MMR/2']
    paths.push(
      '/groups',
      '/groups?view=map',
      '/groups/1',
      '/guide',
      '/models',
      '/analyze',
      '/batches',
      '/nowhere',
    )
    for (const path of paths) {
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      const { violations } = await new AxeBuilder({ page }).analyze()
      const found = violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(' ')}`)
      expect(found, path).toEqual([])
    }
  })
}
