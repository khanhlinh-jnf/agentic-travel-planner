import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import path from 'node:path'
import fs from 'node:fs'

test('Gemini start failure keeps the explanation and original request visible', async ({
  page,
}) => {
  const message = 'Gemini tạm thời không sẵn sàng (503). Đã thử 3 lần.'
  await page.route('**/api/trips/start/stream', (route) =>
    route.fulfill({
      contentType: 'text/event-stream',
      body: [
        {
          type: 'progress',
          data: {
            actor: 'workflow',
            status: 'running',
            kind: 'run',
            thread_id: 'failed-intake',
            seq: 0,
          },
        },
        {
          type: 'progress',
          data: { actor: 'parse_request', status: 'error', kind: 'node', seq: 1 },
        },
        { type: 'error', data: { message } },
      ]
        .map((event) => 'data: ' + JSON.stringify(event) + '\n\n')
        .join(''),
    }),
  )
  await page.route('**/api/trips/failed-intake', (route) =>
    route.fulfill({
      json: {
        thread_id: 'failed-intake',
        status: 'running',
        phase: 'initial',
        interrupt: null,
        state: { raw_request: 'Tôi muốn đi Đà Nẵng.', errors: [], warnings: [] },
        observability: { runs: [], latest: { status: 'error', events: [] } },
      },
    }),
  )
  await page.goto('/')
  await page.getByLabel('Bạn đang nghĩ về chuyến đi nào?').fill('Tôi muốn đi Đà Nẵng.')
  await page.getByRole('button', { name: 'Lập kế hoạch', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText(message)
  await expect(page.locator('.message--user')).toContainText('Tôi muốn đi Đà Nẵng.')
  await expect(page).toHaveURL(/#\/plan$/)
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: width < 500 ? 844 : 900 })
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    ).toBeLessThanOrEqual(1)
    await page.screenshot({
      path: path.resolve('../.cache/ui-review', 'retry-request-' + width + '.png'),
      animations: 'disabled',
    })
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByRole('button', { name: 'Kiểm tra trạng thái', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Thử lại yêu cầu', exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Thử lại yêu cầu', exact: true })).toBeVisible()
  await page.route('**/api/trips/failed-intake/retry/stream', (route) =>
    route.fulfill({
      contentType: 'text/event-stream',
      body:
        'data: ' +
        JSON.stringify({
          type: 'result',
          data: {
            thread_id: 'failed-intake',
            status: 'awaiting_input',
            phase: 'clarification',
            interrupt: { kind: 'clarification', message: 'Bạn khởi hành từ đâu?', questions: [] },
            state: {
              raw_request: 'Tôi muốn đi Đà Nẵng.',
              trip_request: { destination: 'Đà Nẵng' },
              errors: [],
              warnings: [],
            },
            observability: { runs: [], latest: null },
          },
        }) +
        '\n\n',
    }),
  )
  let starts = 0
  page.on('request', (request) => {
    if (request.url().endsWith('/start/stream')) starts++
  })
  const retry = page.waitForRequest('**/failed-intake/retry/stream')
  await page.getByRole('button', { name: 'Thử lại yêu cầu', exact: true }).click()
  expect((await retry).postDataJSON()).toEqual({})
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByLabel('Bổ sung thông tin chuyến đi')).toBeEnabled()
  await expect(page.locator('.message--user')).toHaveCount(1)
  expect(starts).toBe(0)
})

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
