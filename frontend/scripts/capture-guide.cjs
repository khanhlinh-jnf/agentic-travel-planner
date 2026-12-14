/** Run with node scripts/capture-guide.cjs against the isolated --demo UI on 5176. */
const { chromium, expect } = require('@playwright/test')
const path = require('node:path')
const fs = require('node:fs')
const out = path.resolve(__dirname, '../public/guide')
fs.mkdirSync(out, { recursive: true })

async function capture(page) {
  const button = (name) => page.getByRole('button', { name, exact: true })
  const el = (selector) => page.locator(selector).first()
  async function snap(name, selector, end = selector, margin = 8) {
    await page.evaluate(() => document.fonts.ready)
    await page.waitForTimeout(350)
    const startBox = await el(selector).boundingBox()
    const endBox = await el(end).boundingBox()
    const x = Math.max(0, startBox.x - margin),
      y = Math.max(0, startBox.y - margin)
    const clip = {
      x,
      y,
      width: endBox.x + endBox.width - x + margin,
      height: endBox.y + endBox.height - y + margin,
    }
    await page.screenshot({
      path: path.join(out, name + '.jpg'),
      type: 'jpeg',
      quality: 94,
      animations: 'disabled',
      clip,
    })
    console.log(name, Math.round(clip.width), Math.round(clip.height))
  }
  await page.goto('/#/demo')
  const caps = await (await page.request.get('/api/capabilities')).json()
  expect(caps).toMatchObject({
    llm_mode: 'mock',
    travel_data_mode: 'mock',
    trip_persistence: 'memory',
  })
  await expect(button('Lập kế hoạch')).toBeEnabled()
  await expect(el('.trip-composer textarea')).toHaveValue('Tôi muốn đi Đà Nẵng.')
  await snap('start', '.trip-composer', '.trip-composer', 14)
  await button('Lập kế hoạch').click()
  const reply = el('#assistant-reply')
  await expect(reply).toBeEnabled({ timeout: 45000 })
  await reply.fill(
    'Khởi hành từ TP.HCM, từ 2027-01-13 đến 2027-01-16, 2 người, ngân sách 20 triệu VND, thích biển và ẩm thực.',
  )
  await snap('clarify', '.workspace-grid')
  await button('Gửi yêu cầu cho trợ lý').click()
  const ready = () => expect(button('Duyệt kế hoạch')).toBeVisible({ timeout: 75000 })
  await ready()
  const fetchTrip = async () =>
    (await page.request.get('/api/trips/' + page.url().split('/trip/')[1])).json()
  const original = (await fetchTrip()).state.trip_plan
  console.log(
    'initial',
    original.recommended_flight.departure_time,
    original.recommended_hotel.name,
  )
  async function activity() {
    await el('.agent-activity summary').click()
    await el('.agent-activity').evaluate((e) =>
      e.scrollIntoView({ block: 'start', behavior: 'instant' }),
    )
    await el('.center-scroll').evaluate((e) => (e.scrollTop = 0))
  }
  await activity()
  await el('.mcp-task').evaluate((e) =>
    e.parentElement.parentElement.parentElement.scrollIntoView({
      block: 'start',
      behavior: 'instant',
    }),
  )
  await snap('search', '.assistant-panel', '.itinerary-panel')
  await el('.stays-heading').evaluate((e) =>
    e.scrollIntoView({ block: 'start', behavior: 'instant' }),
  )
  await snap('hotel', '.night-selections', '.hotel-detail', 18)
  await button('Xem lịch trình chi tiết').click()
  await expect(el('.day-header')).toBeVisible()
  await page.getByRole('tab', { name: /Ngày 2/ }).click()
  await el('.activity-place').first().click()
  await el('.center-scroll').evaluate((e) => (e.scrollTop = 0))
  await snap('itinerary', '.itinerary-panel')
  await el('#center-tab-travel').click()
  await el('.agent-activity summary').click()
  await reply.fill('Tôi muốn bay sau 14:00, giữ nguyên khách sạn.')
  await el('.assistant-scroll').evaluate((e) => (e.scrollTop = e.scrollHeight))
  await snap('edit', '.assistant-panel', '.itinerary-panel')
  await button('Gửi yêu cầu cho trợ lý').click()
  await expect(el('.flight-option.is-selected')).toContainText(/14[:h]30/, { timeout: 60000 })
  await ready()
  const result = await fetchTrip()
  const changed = result.state.trip_plan
  const nodes = result.observability.latest.events
    .filter((e) => e.kind === 'node' && e.status === 'running')
    .map((e) => e.actor)
  console.log('revision', changed.recommended_flight.departure_time, nodes)
  expect(changed.selected_hotel_id).toBe(original.selected_hotel_id)
  expect(nodes).toContain('flight_agent')
  expect(nodes).not.toContain('hotel_agent')
  expect(nodes).not.toContain('place_agent')
  await activity()
  await snap('revision', '.assistant-panel', '.itinerary-panel')
  await el('#center-tab-budget').click()
  await snap('budget', '.itinerary-panel')
  await el('#center-tab-itinerary').click()
  await button('Xem dạng bảng').click()
  await snap('export', 'dialog')
  await page.keyboard.press('Escape')
  await button('Duyệt kế hoạch').click()
  await snap('approve', 'dialog')
  await button('Xác nhận kế hoạch').click()
  await expect(el('.confirmed-label')).toBeVisible({ timeout: 45000 })
  await page.locator('.top-nav').getByText('Chuyến đi của tôi').click()
  await expect(el('.saved-trip-card')).toBeVisible()
  await snap('saved', '.filter-buttons', '.saved-trip-card', 18)
}
;(async () => {
  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const page = await browser.newPage({
      baseURL: 'http://127.0.0.1:5176',
      viewport: { width: 1440, height: 1020 },
      deviceScaleFactor: 1.25,
      reducedMotion: 'reduce',
    })
    try {
      await capture(page)
    } catch (error) {
      await page.screenshot({ path: path.resolve(__dirname, '../../.cache/guide-failed.png') })
      throw error
    }
  } finally {
    await browser.close()
  }
})().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
