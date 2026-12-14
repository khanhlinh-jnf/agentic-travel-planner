import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

const vietnamese =
  'Ă Â Đ Ê Ô Ơ Ư ă â đ ê ô ơ ư Ắ Ằ Ẳ Ẵ Ặ Ấ Ầ Ẩ Ẫ Ậ Ế Ề Ể Ễ Ệ Ố Ồ Ổ Ỗ Ộ Ớ Ờ Ở Ỡ Ợ Ứ Ừ Ử Ữ Ự Ỳ Ỷ Ỹ Ỵ ắ ằ ẳ ẵ ặ ấ ầ ẩ ẫ ậ ế ề ể ễ ệ ố ồ ổ ỗ ộ ớ ờ ở ỡ ợ ứ ừ ử ữ ự ỳ ỷ ỹ ỵ Một chuyến Đà Nẵng, Phú Quốc. Đi đâu để thấy điều mới?'

test('Vietnamese typography uses complete bundled fonts without system glyph fallback', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const failedFonts: string[] = []
  page.on('requestfailed', (request) => {
    if (/\.(?:woff2?|ttf)(?:\?|$)/.test(request.url())) failedFonts.push(request.url())
  })
  await page.goto('/')
  await page.evaluate(async (text) => {
    const probe = document.createElement('div')
    probe.id = 'font-probe'
    probe.style.cssText = 'position:absolute;left:-10000px;top:0;width:2000px;white-space:nowrap'
    for (const [id, family, style, weight] of [
      ['editorial-normal', 'var(--font-editorial)', 'normal', '400'],
      ['editorial-italic', 'var(--font-editorial)', 'italic', '400'],
      ['ui-normal', 'var(--font-ui)', 'normal', '400'],
      ['ui-semibold', 'var(--font-ui)', 'normal', '600'],
    ]) {
      const span = document.createElement('span')
      span.id = id
      span.style.cssText = `display:block;font-family:${family};font-style:${style};font-weight:${weight};font-size:32px`
      span.textContent = text + ' ' + text.normalize('NFD')
      probe.append(span)
    }
    document.body.append(probe)
    probe.getBoundingClientRect()
    await document.fonts.ready
  }, vietnamese)

  const cdp = await page.context().newCDPSession(page)
  await cdp.send('DOM.enable')
  await cdp.send('CSS.enable')
  const { root } = await cdp.send('DOM.getDocument')
  const reports = []
  for (const selector of [
    '.hero-copy h1',
    '.section-heading h2',
    '.destination-caption h3',
    '#editorial-normal',
    '#editorial-italic',
    '#ui-normal',
    '#ui-semibold',
  ]) {
    const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector })
    const { fonts } = await cdp.send('CSS.getPlatformFontsForNode', { nodeId })
    reports.push({ selector, fonts })
    expect(fonts.length, `No rendered glyphs in ${selector}`).toBeGreaterThan(0)
    expect(
      fonts.filter((font) => !font.isCustomFont),
      `System fallback in ${selector}: ${JSON.stringify(fonts)}`,
    ).toEqual([])
  }
  expect(failedFonts).toEqual([])
  await page.locator('#font-probe').evaluate((element) => element.remove())

  const output = path.resolve('..', '.cache', 'ui-review')
  fs.mkdirSync(output, { recursive: true })
  fs.writeFileSync(path.join(output, 'font-glyph-audit.json'), JSON.stringify(reports, null, 2))
  for (const width of [1440, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 })
    await page.evaluate(() => document.fonts.ready)
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
    ).toBe(true)
    if (width >= 768) {
      const geometry = await page.evaluate(() => {
        const image = document.querySelector('.hero-photo')!.getBoundingClientRect()
        const copy = ['.hero-copy h1', '.hero-copy > p'].flatMap((selector) => {
          const range = document.createRange()
          range.selectNodeContents(document.querySelector(selector)!)
          return Array.from(range.getClientRects(), (rect) => rect.right)
        })
        return { copyRight: Math.max(...copy), imageLeft: image.left }
      })
      expect(geometry.copyRight, `Hero text overlaps photograph at ${width}px`).toBeLessThanOrEqual(
        geometry.imageLeft - 8,
      )
    }
    await page.screenshot({ path: path.join(output, `fonts-fixed-${width}.png`), fullPage: true })
  }
})
