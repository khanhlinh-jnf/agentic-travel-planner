import { test, expect } from '@playwright/test'
import path from 'node:path'

test('compact workspace puts trip facts on the title row without changing typography', async ({
  page,
}) => {
  await page.goto('/')
  await page
    .getByLabel('Bạn đang nghĩ về chuyến đi nào?')
    .fill(
      'Tôi muốn đi từ TP.HCM đến Phú Quốc từ 2099-01-14 đến 2099-01-17, 2 người, ngân sách 25 triệu VND.',
    )
  await page.getByRole('button', { name: 'Lập kế hoạch', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true })).toBeVisible({
    timeout: 65000,
  })
  for (const [width, height] of [
    [1440, 900],
    [1920, 1080],
    [390, 844],
    [320, 844],
  ]) {
    await page.setViewportSize({ width, height })
    await page.evaluate(() => document.fonts.ready)
    const sizes = await page.evaluate(() => {
      const header = document.querySelector('.site-header')!
      const heading = document.querySelector('.workspace-title h1')!
      const facts = document.querySelector('.trip-facts')!
      const workspace = document.querySelector('.workspace-grid')!
      return {
        header: header.getBoundingClientRect().height,
        title: heading.getBoundingClientRect().toJSON(),
        facts: facts.getBoundingClientRect().toJSON(),
        titleSize: getComputedStyle(heading).fontSize,
        factsSize: getComputedStyle(facts).fontSize,
        top: workspace.getBoundingClientRect().top,
        headings: [...document.querySelectorAll('.panel-heading,.center-panel-heading')].map(
          (el) => ({
            height: el.getBoundingClientRect().height,
            font: getComputedStyle(el.querySelector('h2') || el.querySelector('button')!).fontSize,
          }),
        ),
        overflow: document.documentElement.scrollWidth - innerWidth,
      }
    })
    expect(sizes.overflow).toBeLessThanOrEqual(1)
    if (width >= 768) {
      expect(sizes.header).toBe(64)
      expect(sizes.titleSize).toBe('34px')
      expect(sizes.factsSize).toBe('13px')
      expect(sizes.facts.top).toBeLessThan(sizes.title.bottom)
      expect(sizes.top).toBeLessThan(190)
      expect(sizes.headings.map((head) => head.height)).toEqual([52, 52, 52])
      expect(sizes.headings.map((head) => head.font)).toEqual(['16px', '15px', '16px'])
    }
    await page.screenshot({
      path: path.resolve('../.cache/ui-review', 'compact-workspace-' + width + '.png'),
      animations: 'disabled',
    })
  }
})
