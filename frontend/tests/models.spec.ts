import { expect, test } from '@playwright/test'
import path from 'node:path'

const models = ['gpt-6-luna', 'gpt-6.1-terra', 'gemini-3.5-flash-lite']
for (const [index, model] of models.entries()) {
  test('select and submit ' + model, async ({ page }) => {
    await page.route('**/api/capabilities', (route) =>
      route.fulfill({
        json: {
          llm_mode: 'live',
          llm_provider: 'openai',
          openai_gateway: 'ModelAPI.vn',
          llm_model: models[0],
          available_models: models,
          travel_data_mode: 'mock',
          trip_persistence: 'memory',
        },
      }),
    )
    await page.route('**/api/trips/start/stream', (route) =>
      route.fulfill({
        contentType: 'text/event-stream',
        body: 'data: {"type":"error","data":{"message":"test error"}}\n\n',
      }),
    )
    const width = [1440, 390, 320][index]
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/')
    const picker = page.getByRole('combobox', { name: 'Mô hình AI cho chuyến đi' })
    await expect(picker).toHaveValue(models[0])
    await expect(picker.locator('option')).toHaveCount(3)
    if (index) await picker.selectOption(model)
    await expect(picker).toHaveValue(model)
    await expect(page.locator('#prompt-hint').getByText(/ModelAPI.vn/)).toHaveCount(
      index === 2 ? 0 : 1,
    )
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
    ).toBeTruthy()
    const prompt = page.locator('#trip-prompt')
    await prompt.focus()
    const outlineTop = await prompt.evaluate((node) => {
      const style = getComputedStyle(node)
      return (
        node.getBoundingClientRect().top -
        parseFloat(style.outlineWidth) -
        parseFloat(style.outlineOffset)
      )
    })
    const pickerBottom = await picker.evaluate((node) => node.getBoundingClientRect().bottom)
    expect(outlineTop - pickerBottom).toBeGreaterThanOrEqual(8)
    const hintTop = await page
      .locator('#prompt-shortcut')
      .evaluate((node) => node.getBoundingClientRect().top)
    const promptBottom = await prompt.evaluate((node) => node.getBoundingClientRect().bottom)
    expect(hintTop - promptBottom).toBeGreaterThanOrEqual(12)
    await page.locator('#trip-input').screenshot({
      path: path.resolve('../.cache/ui-review', 'model-choice-' + width + '.png'),
      animations: 'disabled',
    })
    await page.locator('#trip-prompt').fill('Tôi muốn đi Đà Nẵng.')
    const posted = page.waitForRequest('**/api/trips/start/stream')
    await page.getByRole('button', { name: 'Lập kế hoạch', exact: true }).click()
    expect((await posted).postDataJSON().llm_model).toBe(model)
    await expect(page.getByRole('alert')).toContainText('test error')
  })
}
