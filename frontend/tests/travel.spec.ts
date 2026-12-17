import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import ExcelJS from 'exceljs/dist/exceljs.min.js'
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
  await expect(page.locator('#center-tab-travel')).toHaveAttribute('aria-selected', 'true')
  await page.getByRole('button', { name: 'Xem lịch trình chi tiết', exact: true }).click()
  await expect(page.locator('#center-tab-itinerary')).toHaveAttribute('aria-selected', 'true')
}

test('day tracker shows meals and exports the whole itinerary with working links and formulas', async ({
  page,
}) => {
  await startPlan(page)
  const days = page.locator('.day-selector')
  const scroll = page.locator('#center-content')
  const date = days.locator('small').first()
  await expect(date).toBeVisible()
  await expect(page.locator('.verification-help')).toContainText('Cần xác minh')
  await expect(page.locator('.tracker-open')).toHaveCSS('font-weight', '700')
  await scroll.evaluate((node) => {
    node.scrollTop = 330
  })
  await expect(date).toBeHidden()
  await expect(days.locator('button > span').first()).toHaveCSS('font-weight', '400')
  await expect(page.locator('.verification-help span')).toHaveCSS('font-weight', '400')
  expect(await days.evaluate((node) => node.offsetHeight)).toBeLessThanOrEqual(44)
  expect(Math.abs((await days.boundingBox())!.y - (await scroll.boundingBox())!.y)).toBeLessThan(2)
  await page.screenshot({
    path: path.join(screenshots, 'compact-days.png'),
    animations: 'disabled',
  })
  await scroll.evaluate((node) => {
    node.scrollTop = 0
  })
  await expect(date).toBeVisible()
  await page.getByRole('button', { name: 'Xem dạng bảng' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('.tracker-day')).toHaveCount(4)
  const rows = dialog.locator('.tracker-row')
  const count = await rows.count()
  const meals = rows.filter({ hasText: /Ăn (sáng|trưa|tối) ·/ })
  await expect(meals).toHaveCount(10)
  await expect(meals.locator('a[href^="https://www.google.com/maps/"]')).toHaveCount(10)
  await expect(dialog).toContainText('mì Quảng đặc biệt')
  await expect(dialog).toContainText('Quê Xưa')
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 })
    await expect
      .poll(() => dialog.locator('.tracker-list').evaluate((e) => e.scrollWidth - e.clientWidth))
      .toBeLessThanOrEqual(1)
    await page.screenshot({
      path: path.join(screenshots, 'tracker-' + width + '.png'),
      animations: 'disabled',
    })
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  const violations = (
    await new AxeBuilder({ page })
      .include('dialog')
      .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
      .analyze()
  ).violations
  expect(violations).toEqual([])
  await dialog.getByLabel('Lọc theo ngày').selectOption('2')
  await expect(dialog.locator('.tracker-day')).toHaveCount(1)
  const downloading = page.waitForEvent('download', { timeout: 20000 })
  await dialog.getByRole('button', { name: 'Tải Excel toàn chuyến' }).click()
  const download = await downloading
  const filename = path.join(screenshots, download.suggestedFilename())
  await download.saveAs(filename)
  const book = new ExcelJS.Workbook()
  await book.xlsx.load(fs.readFileSync(filename))
  const sheet = book.getWorksheet('Lịch trình')!
  expect(sheet.rowCount).toBe(count + 1)
  expect(sheet.getCell('A2').value).toBeInstanceOf(Date)
  expect(sheet.getCell('E3').hyperlink).toContain('https://www.google.com/maps/search/')
  expect(sheet.getCell('H3').dataValidation.type).toEqual('list')
  expect(sheet.getCell('F3').value).toEqual(120000)
  expect(book.getWorksheet('Ngân sách')!.getCell('C2').formula).toBe("SUM('Lịch trình'!G:G)")
  await page.keyboard.press('Escape')
  await expect(dialog).not.toBeVisible()
})

test('discover is responsive, accessible, and uses local photographs', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await page.evaluate(() => document.fonts.ready)
  await expect(page.locator('.hero-signature a')).toHaveAttribute(
    'href',
    'https://www.linkedin.com/in/linh-nguyen-t-khanh-9a3913341/',
  )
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
  const activity = page.locator('.agent-activity')
  await activity.locator('summary').click()
  const initialResult = await (await page.request.get(`/api/trips/${originalThread}`)).json()
  const mcpCalls = initialResult.observability.latest.events.filter(
    (event: { kind: string; status: string }) =>
      event.kind === 'tool' && event.status === 'running',
  )
  await expect(activity.locator('.mcp-task')).toHaveCount(mcpCalls.length)
  expect(mcpCalls.length).toBeGreaterThan(0)
  await expect(activity.getByText('MCP mô phỏng', { exact: true }).first()).toBeVisible()
  expect(
    await page
      .locator('.workspace-title')
      .evaluate((element) => element.getBoundingClientRect().height),
  ).toBeLessThan(100)
  await activity.locator('summary').click()
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: path.join(screenshots, 'workspace-desktop.png'), fullPage: true })
  const violations = (
    await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  ).violations
  expect(violations).toEqual([])
  const resize = page.getByRole('separator', { name: 'Chiều rộng khung trợ lý' })
  const originalWidth = Number(await resize.getAttribute('aria-valuenow'))
  await resize.focus()
  await page.keyboard.press('ArrowRight')
  await expect(resize).toHaveAttribute(
    'aria-valuenow',
    String(Math.min(Number(await resize.getAttribute('aria-valuemax')), originalWidth + 20)),
  )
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
  const selectedHotelText = await hotelSelect.locator('option:checked').textContent()
  await page.getByRole('tab', { name: 'Ngân sách', exact: true }).click()
  await expect(page.getByRole('heading', { name: /₫/ })).toBeVisible()
  await page.getByRole('tab', { name: 'Lịch trình', exact: true }).click()
  await expect(page.locator('.day-accommodation strong')).toHaveText(
    selectedHotelText!.split(' · ')[0],
  )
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
  if (options.length > 1) expect(body.state.trip_plan.hotel_stays[0].hotel.id).toBe(options[1])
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

test('provider photos load, keep map actions, and show an honest broken-image state', async ({
  page,
}) => {
  await startPlan(page)
  const thread = page.url().split('/trip/')[1]
  // Test-only imagery on the offline fixture; production provider results are unchanged.
  const image = new URL('/images/da-nang.webp?test=provider-photo', page.url()).href
  await page.route(`**/api/trips/${thread}`, async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    const activity = body.state.trip_plan.itinerary[0].activities.find(
      (item: { place_name: string | null }) => item.place_name,
    )
    activity.image_url = image
    await route.fulfill({ response, json: body })
  })
  await page.reload()
  const media = page.locator('.activity-media').first()
  await page.getByRole('button', { name: 'Xem lịch trình chi tiết', exact: true }).click()
  await media.scrollIntoViewIfNeeded()
  await expect(media.locator('.provider-photo')).toHaveAttribute('data-state', 'loaded')
  const mapAction = media.getByRole('button', { name: /trên bản đồ/ })
  await mapAction.click()
  await expect(page.locator('.activity-card.is-selected')).toHaveCount(1)
  const height = await media.evaluate((element) => element.getBoundingClientRect().height)
  await page.route('**/images/da-nang.webp?test=provider-photo', (route) => route.abort())
  await page.reload()
  await page.getByRole('button', { name: 'Xem lịch trình chi tiết', exact: true }).click()
  await media.scrollIntoViewIfNeeded()
  await expect(media.locator('.provider-photo')).toHaveAttribute('data-state', 'error')
  await expect(media.getByText('Ảnh tạm thời không tải được')).toBeVisible()
  expect(await media.evaluate((element) => element.getBoundingClientRect().height)).toBeCloseTo(
    height,
    -1,
  )
})

test('reduced motion and keyboard navigation stay usable', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Đến nội dung chính' })).toBeFocused()
  await page.getByRole('button', { name: 'Hướng dẫn' }).click()
  await page.getByRole('button', { name: 'Phóng to ảnh bước 1', exact: true }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await page.locator('.top-nav').getByText('Khám phá').click()
  expect(
    await page.locator('.hero-copy').evaluate((element) => getComputedStyle(element).animationName),
  ).toBe('none')
})

test('mobile accessibility and geocoded map markers synchronize with the itinerary', async ({
  page,
}) => {
  // Exercise marker synchronization without depending on the public Photon demo's quota.
  // Public geocoder availability is separate from this UI interaction test.
  let locationIndex = 0
  await page.route('https://photon.komoot.io/api/**', (route) => {
    const query = new URL(route.request().url()).searchParams.get('q') || ''
    const index = locationIndex++
    return route.fulfill({
      json: {
        features: [
          {
            geometry: {
              type: 'Point',
              coordinates: [108.2 + (index % 3) * 0.02, 16.04 + index * 0.01],
            },
            properties: { name: query, osm_key: 'tourism' },
          },
        ],
      },
    })
  })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 390, height: 844 })
  await startPlan(page)
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze())
      .violations,
  ).toEqual([])
  await page.getByRole('tab', { name: 'Bản đồ', exact: true }).click()
  await expect(page.locator('.map-legend')).not.toContainText('Đang xác định vị trí', {
    timeout: 45_000,
  })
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
