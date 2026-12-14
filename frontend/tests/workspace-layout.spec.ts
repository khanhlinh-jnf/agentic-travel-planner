import { expect, test } from '@playwright/test'
import { desktopWorkspaceWidth, panelWidths } from '../src/lib/workspaceLayout'

test('workspace keeps bounded margins and proportional panels on wide displays', () => {
  for (const viewport of [1200, 1440, 1920, 2560, 3440]) {
    const container = desktopWorkspaceWidth(viewport)
    const margin = (viewport - container) / 2
    expect(margin).toBeGreaterThanOrEqual(24)
    expect(margin).toBeLessThanOrEqual(40)
    const { assistant, map } = panelWidths(container)
    const available = container - 28
    const details = available - assistant - map
    expect(details).toBeGreaterThanOrEqual(360)
    if (viewport >= 1440) {
      expect(assistant / available).toBeCloseTo(23 / 98, 2)
      expect(map / available).toBeCloseTo(28 / 98, 2)
      expect(details / available).toBeCloseTo(47 / 98, 2)
    }
  }
  expect(panelWidths(desktopWorkspaceWidth(2560)).assistant).toBeGreaterThan(420)
  expect(panelWidths(desktopWorkspaceWidth(2560)).map).toBeGreaterThan(560)
})

test('custom widths scale without squeezing the readable details column', () => {
  const custom = { assistant: 0.4, map: 0.4 }
  for (const viewport of [1200, 1920, 3440]) {
    const container = desktopWorkspaceWidth(viewport)
    const { assistant, map } = panelWidths(container, custom)
    expect(assistant).toBeGreaterThanOrEqual(280)
    expect(map).toBeGreaterThanOrEqual(280)
    expect(container - 28 - assistant - map).toBeGreaterThanOrEqual(360)
  }
})
