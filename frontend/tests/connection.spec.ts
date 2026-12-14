import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import path from 'node:path'
import fs from 'node:fs'

test('cold backend keeps the homepage usable, reports connection state, and recovers', async ({
  page,
}) => {
  await page.route('**/api/capabilities', (route) =>
    route.fulfill({ status: 503, body: 'Starting' }),
  )
  await page.goto('/')
  await expect(
    page.getByRole('button', { name: 'Đang kết nối trợ lý…', exact: true }),
  ).toBeDisabled()
  await expect(page.getByRole('status')).toContainText('Đang kết nối với trợ lý', {
    timeout: 10_000,
  })
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()).violations,
  ).toEqual([])
  const folder = path.resolve('..', '.cache', 'ui-review')
  fs.mkdirSync(folder, { recursive: true })
  await page.screenshot({ path: path.join(folder, 'cold-start-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(
    true,
  )
  await page.screenshot({ path: path.join(folder, 'cold-start-mobile.png'), fullPage: true })
  await page.unroute('**/api/capabilities')
  await expect(page.getByRole('button', { name: 'Lập kế hoạch', exact: true })).toBeEnabled({
    timeout: 15_000,
  })
  await expect(page.getByRole('status')).toHaveCount(0)
})
