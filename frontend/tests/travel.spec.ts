import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import fs from 'node:fs'
import path from 'node:path'

const screenshots = path.resolve('..', '.cache', 'ui-review')
fs.mkdirSync(screenshots, { recursive: true })
const message =
  'Tôi muốn đi từ TP.HCM đến Đà Nẵng từ 2099-10-15 đến 2099-10-18, 2 người, ngân sách 20 triệu VND, thích biển và ẩm thực.'

test.beforeEach(async ({ request }) => {
  const response = await request.get('/api/capabilities')
  expect(await response.json()).toMatchObject({ llm_mode: 'mock', travel_data_mode: 'mock' })
})

async function noOverflow(page: import('@playwright/test').Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true)
}
async function startPlan(page: import('@playwright/test').Page) {
  await page.goto('/')
  await page.getByLabel('Bạn đang nghĩ về chuyến đi nào?').fill(message)
  await page.getByRole('button', { name: 'Lập kế hoạch', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true })).toBeVisible({
    timeout: 60_000,
  })
}

test('discover is responsive, accessible, and uses local photographs', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await page.evaluate(() => document.fonts.ready)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect
    .poll(() =>
      page.locator('.hero-photo img').evaluate((image: HTMLImageElement) => image.naturalWidth),
    )
    .toBeGreaterThan(0)
  const violations = (
    await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  ).violations
  expect(violations).toEqual([])
  for (const width of [1440, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 })
    await noOverflow(page)
    await page.screenshot({ path: path.join(screenshots, `discover-${width}.png`), fullPage: true })
  }
  await page.getByRole('button', { name: 'Lên kế hoạch đi Đà Nẵng' }).click()
  await expect(page.getByLabel('Bạn đang nghĩ về chuyến đi nào?')).toHaveValue(/TP.HCM.*Đà Nẵng/)
  await page.getByRole('button', { name: 'Ngày linh hoạt' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByLabel('Số người', { exact: true }).fill('3')
  await page.getByRole('button', { name: 'Lưu tùy chọn' }).click()
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await expect(page.getByRole('button', { name: '3 người' })).toBeVisible()
  expect(errors).toEqual([])
})

test('real API workflow streams, revises selectively, looks up options, approves, and restores', async ({
  page,
}) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await startPlan(page)
  const originalThread = page.url().split('/trip/')[1]
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: path.join(screenshots, 'workspace-desktop.png'), fullPage: true })
  const violations = (
    await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  ).violations
  expect(violations).toEqual([])
  const resize = page.getByRole('separator', { name: 'Chiều rộng khung trợ lý' })
  await resize.focus()
  await page.keyboard.press('ArrowRight')
  await expect(resize).toHaveAttribute('aria-valuenow', '380')
  await page.getByRole('button', { name: 'Thu gọn trợ lý' }).click()
  await page.getByRole('button', { name: 'Mở trợ lý' }).click()
  await page.getByRole('tab', { name: 'Di chuyển & ở' }).click()
  await page.getByRole('button', { name: 'Tra nơi bán vé' }).click()
  await expect(page.locator('.lookup-result')).toBeVisible()
  await page.getByRole('button', { name: 'Tra lại giá & phòng' }).click()
  await expect(page.locator('.lookup-result')).toHaveCount(2)
  const hotelSelect = page.getByLabel('Khách sạn đêm 1')
  const options = await hotelSelect
    .locator('option')
    .evaluateAll((elements) => elements.map((element) => (element as HTMLOptionElement).value))
  if (options.length > 1) await hotelSelect.selectOption(options[1])
  await page.getByRole('tab', { name: 'Ngân sách', exact: true }).click()
  await expect(page.getByRole('heading', { name: /₫/ })).toBeVisible()
  await page.getByRole('tab', { name: 'Lịch trình', exact: true }).click()
  await page.getByRole('button', { name: 'Chỉnh ngày 1', exact: true }).click()
  await page
    .getByLabel('Bạn muốn thay đổi gì?')
    .fill('Thêm thời gian nghỉ ngơi, bớt hoạt động buổi sáng.')
  await page.getByRole('button', { name: 'Gửi yêu cầu chỉnh sửa' }).click()
  await expect(page.getByLabel('Điều chỉnh cùng trợ lý')).toHaveValue(/Thêm thời gian nghỉ ngơi/)
  await page.getByRole('button', { name: 'Gửi yêu cầu cho trợ lý' }).click()
  await expect(page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true })).toBeVisible({
    timeout: 60_000,
  })
  expect(page.url()).toContain(originalThread)
  const response = await page.request.get(`/api/trips/${originalThread}`)
  const body = await response.json()
  expect(
    body.observability.runs
      .at(-1)
      .events.filter(
        (event: { kind: string; actor: string; status: string }) =>
          event.kind === 'node' && event.status === 'running',
      )
      .map((event: { actor: string }) => event.actor),
  ).not.toContain('flight_agent')
  await page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('không đặt vé')
  await page.getByRole('button', { name: 'Xác nhận kế hoạch' }).click()
  await expect(page.locator('.confirmed-label')).toBeVisible({ timeout: 60_000 })
  await page.getByRole('button', { name: 'Chuyến đi của tôi', exact: true }).first().click()
  await expect(page.locator('.saved-trip-card')).toHaveCount(1)
  await page.screenshot({ path: path.join(screenshots, 'my-trips-desktop.png'), fullPage: true })
  await page.getByRole('button', { name: 'Xem kế hoạch' }).click()
  await page.reload()
  await expect(page.locator('.confirmed-label')).toBeVisible()
  expect(errors).toEqual([])
})

test('mobile handles clarification, focused views, and saved trips', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Bạn đang nghĩ về chuyến đi nào?').fill('Tôi muốn đi Đà Nẵng.')
  await page.getByRole('button', { name: 'Lập kế hoạch', exact: true }).click()
  await expect(page.getByLabel('Bổ sung thông tin chuyến đi')).toBeEnabled({ timeout: 60_000 })
  await page.screenshot({
    path: path.join(screenshots, 'clarification-mobile.png'),
    fullPage: true,
  })
  await page
    .getByLabel('Bổ sung thông tin chuyến đi')
    .fill(
      'Khởi hành từ TP.HCM, từ 2099-10-15 đến 2099-10-18, 2 người, ngân sách 20 triệu VND, thích biển.',
    )
  await page.getByRole('button', { name: 'Gửi yêu cầu cho trợ lý' }).click()
  await expect(page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true })).toBeVisible({
    timeout: 60_000,
  })
  await noOverflow(page)
  await page.screenshot({ path: path.join(screenshots, 'workspace-mobile.png'), fullPage: true })
  await page.getByRole('tab', { name: 'Bản đồ', exact: true }).click()
  await expect(page.locator('.leaflet-map')).toBeVisible()
  await noOverflow(page)
  await page.screenshot({ path: path.join(screenshots, 'map-mobile.png'), fullPage: true })
  await page.getByRole('tab', { name: 'Trợ lý', exact: true }).click()
  await expect(page.getByLabel('Điều chỉnh cùng trợ lý')).toBeVisible()
  await page.getByRole('button', { name: 'Chuyến đi của tôi', exact: true }).first().click()
  await page.screenshot({ path: path.join(screenshots, 'my-trips-mobile.png'), fullPage: true })
})

test('a missing backend thread retains an honest read-only local snapshot', async ({
  page,
  request,
}) => {
  const created = await request.post('/api/trips/start', {
    data: { message, user_id: `stale-test-${Date.now()}` },
  })
  const result = await created.json()
  result.thread_id = 'expired-local-snapshot'
  await page.goto('/')
  await page.evaluate(
    (value) =>
      localStorage.setItem(
        'agentic-travel.trips.v1',
        JSON.stringify([
          { id: value.thread_id, result: value, messages: [], updated: new Date().toISOString() },
        ]),
      ),
    result,
  )
  await page.goto('/#/trip/expired-local-snapshot')
  await expect(page.getByRole('alert')).toContainText('Đang xem bản lưu trên trình duyệt')
  await expect(page.getByRole('button', { name: 'Duyệt kế hoạch', exact: true })).not.toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Đà Nẵng')
})

test('reduced motion and keyboard navigation stay usable', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Đến nội dung chính' })).toBeFocused()
  await page.getByRole('button', { name: 'Cách hoạt động' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).not.toBeVisible()
  expect(
    await page.locator('.hero-copy').evaluate((element) => getComputedStyle(element).animationName),
  ).toBe('none')
})

test('mobile accessibility and real geocoded map markers synchronize with the itinerary', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 390, height: 844 })
  await startPlan(page)
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze())
      .violations,
  ).toEqual([])
  await page.getByRole('tab', { name: 'Bản đồ', exact: true }).click()
  await expect(page.locator('.map-pin').first()).toBeVisible({ timeout: 45_000 })
  await page.locator('.leaflet-marker-icon').first().click()
  await expect(page.locator('.map-selected')).toBeVisible()
  await expect
    .poll(
      () =>
        page
          .locator('.leaflet-tile')
          .evaluateAll((tiles) =>
            tiles.every(
              (tile) =>
                (tile as HTMLImageElement).complete && (tile as HTMLImageElement).naturalWidth > 0,
            ),
          ),
      { timeout: 20_000 },
    )
    .toBe(true)
  await page.screenshot({ path: path.join(screenshots, 'map-mobile.png'), fullPage: true })
  await page.getByRole('tab', { name: 'Bản đồ', exact: true }).focus()
  await page.keyboard.press('ArrowLeft')
  await expect(page.locator('#mobile-tab-itinerary')).toBeFocused()
  await expect(page.locator('.activity-card.is-selected').first()).toBeVisible()
  for (const width of [390, 320, 844]) {
    await page.setViewportSize({ width, height: width === 844 ? 390 : 844 })
    await noOverflow(page)
    await page.screenshot({
      path: path.join(screenshots, `workspace-${width}.png`),
      fullPage: true,
    })
  }
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.locator('.center-scroll').evaluate((element) => {
    element.scrollTop = 0
  })
  await expect
    .poll(
      () =>
        page
          .locator('.leaflet-tile')
          .evaluateAll((tiles) =>
            tiles.every(
              (tile) =>
                (tile as HTMLImageElement).complete && (tile as HTMLImageElement).naturalWidth > 0,
            ),
          ),
      { timeout: 20_000 },
    )
    .toBe(true)
  await page.screenshot({ path: path.join(screenshots, 'workspace-desktop.png'), fullPage: true })
})
