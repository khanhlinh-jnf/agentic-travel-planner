import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import path from 'node:path'

test('primary navigation, illustrated demo and system documentation', async ({ page }) => {
  test.setTimeout(160000)
  const failures: string[] = []
  page.on('pageerror', (e) => failures.push(e.message))
  const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })
  await page.goto('/')
  await expect(nav.getByRole('button')).toHaveCount(4)
  await expect(page.getByRole('button', { name: 'Chuyến đi mới' })).toHaveCount(0)
  for (const [route, title] of [
    ['/', 'Khám phá'],
    ['/trips', 'Chuyến đi của tôi'],
    ['/guide', 'Hướng dẫn'],
    ['/docs', 'Tài liệu'],
  ]) {
    await nav.getByText(title, { exact: true }).click()
    await expect(page).toHaveURL(new RegExp('#' + route + '$'))
    const current = nav.locator('[aria-current=page]')
    await expect(current).toHaveText(title)
    await expect(current).toHaveCSS('background-color', 'rgb(48, 91, 71)')
    await page.evaluate(() => document.fonts.ready)
    if (route === '/guide') {
      const images = page.locator('.walk-image img')
      await expect(images).toHaveCount(11)
      await images.evaluateAll((nodes) =>
        Promise.all(
          nodes.map((el) => {
            const img = el as HTMLImageElement
            img.loading = 'eager'
            return img.decode()
          }),
        ),
      )
      await page.getByRole('button', { name: 'Phóng to ảnh bước 7' }).click()
      await expect(page.getByRole('dialog').locator('img')).toHaveAttribute(
        'src',
        '/guide/revision.jpg',
      )
      await page.keyboard.press('Escape')
      await expect(page.getByRole('dialog')).not.toBeVisible()
      await page.evaluate(() => window.scrollTo(0, 0))
    }
    if (route === '/docs') {
      await expect(page.locator('.book-chapter')).toHaveCount(4)
      await expect(page.locator('.doc-source')).toHaveAttribute(
        'href',
        'https://github.com/khanhlinh-jnf/agentic-travel-planner',
      )
      await page.getByRole('button', { name: 'Đổi điểm đến' }).click()
      await expect(page.locator('.doc-rerun .rerun')).toHaveCount(4)
      await page.getByRole('button', { name: 'Đổi giờ bay' }).click()
      await expect(page.locator('.doc-rerun .rerun')).toHaveCount(2)
      await page.evaluate(() => window.scrollTo(0, 0))
    }
    for (const width of [1440, 390, 320, 768, 1920]) {
      await page.setViewportSize({ width, height: width < 400 ? 844 : width === 1920 ? 1080 : 900 })
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth))
        .toBeLessThanOrEqual(1)
      if (width !== 768 && route !== '/trips')
        await page.screenshot({
          path: path.resolve(
            '../.cache/ui-review',
            'book-' + (route.slice(1) || 'home') + '-' + width + '.png',
          ),
          animations: 'disabled',
        })
    }
    if (route === '/guide' || route === '/docs') {
      if (route === '/guide') {
        await page.getByRole('button', { name: /03.*Đổi giờ bay/ }).click()
        await page
          .locator('.walk-compare')
          .evaluate((el) => el.closest('article')?.scrollIntoView({ block: 'center' }))
        await expect(page.locator('.walk-compare')).toBeInViewport()
        await page.screenshot({
          path: path.resolve('../.cache/ui-review', 'book-compare.png'),
          animations: 'disabled',
        })
      }
      const issues = (
        await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
      ).violations
      expect.soft(issues.map((v) => [v.id, v.nodes.slice(0, 2).map((n) => n.target)])).toEqual([])
    }
  }
  await page.goBack()
  await expect(nav.locator('[aria-current=page]')).toHaveText('Hướng dẫn')
  await page.getByRole('link', { name: 'Thử với câu mẫu' }).first().click()
  await expect(page.locator('.trip-composer textarea')).toHaveValue('Tôi muốn đi Đà Nẵng.')
  expect(failures).toEqual([])
})
