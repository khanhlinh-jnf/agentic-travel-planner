export const PANEL_GAP = 14
export const PANEL_MIN = 280
export const DETAILS_MIN = 360
export type PanelRatios = { assistant: number; map: number }

/** Normalize 23:47:28 over usable space after the two resize channels. */
export function panelWidths(containerWidth: number, ratios?: PanelRatios | null) {
  const available = Math.max(PANEL_MIN * 2 + DETAILS_MIN, containerWidth - PANEL_GAP * 2)
  const assistant = Math.max(
    PANEL_MIN,
    Math.min(
      available - PANEL_MIN - DETAILS_MIN,
      Math.round(available * (ratios?.assistant ?? 23 / 98)),
    ),
  )
  const map = Math.max(
    PANEL_MIN,
    Math.min(available - assistant - DETAILS_MIN, Math.round(available * (ratios?.map ?? 28 / 98))),
  )
  return { assistant, map }
}

export function desktopWorkspaceWidth(viewport: number) {
  return viewport - Math.max(24, Math.min(40, viewport * 0.02)) * 2
}
