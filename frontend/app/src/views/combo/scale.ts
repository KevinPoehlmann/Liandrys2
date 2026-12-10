import { TICK_SECONDS } from './api'

// One time axis for the timeline and the chart. Short combos fill the width; long ones keep a minimum of
// BASE_PPS pixels per second and scroll. Zooming (pps set) overrides both, between fitting and MAX_PPS.

export const BASE_PPS = 120
export const MAX_PPS = 800
const END_MARGIN_TICKS = 12  // room after the last event, so it isn't glued to the edge
const MIN_SECONDS = 3

export interface Scale {
  pps: number  // pixels per second
  fit: number  // the pps that shows the whole fight
  width: number  // of the scrolled content
  viewport: number
  ticks: number  // the axis' length
}

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))

export function computeScale(endTick: number, viewport: number, zoom: number | null): Scale {
  const seconds = Math.max(MIN_SECONDS, (endTick + END_MARGIN_TICKS) * TICK_SECONDS)
  const fit = viewport / seconds
  const pps = clamp(zoom ?? Math.max(fit, BASE_PPS), Math.min(fit, BASE_PPS), MAX_PPS)
  const shownSeconds = Math.max(seconds, viewport / pps)
  return { pps, fit, width: shownSeconds * pps, viewport, ticks: shownSeconds / TICK_SECONDS }
}

export const tickToX = (scale: Scale, tick: number) => tick * TICK_SECONDS * scale.pps
export const xToTick = (scale: Scale, x: number) => x / scale.pps / TICK_SECONDS

/** The zoom and scroll that keep the moment under `anchorX` (pixels from the viewport's left) in place. */
export function zoomAround(scale: Scale, factor: number, anchorX: number, scrollLeft: number) {
  const seconds = (scrollLeft + anchorX) / scale.pps
  const pps = clamp(scale.pps * factor, Math.min(scale.fit, BASE_PPS), MAX_PPS)
  return { zoom: pps, scrollLeft: Math.max(0, seconds * pps - anchorX) }
}

/** A dragged position in whole ticks, pulled to the nearest event within `tolerancePx`. */
export function snapTick(scale: Scale, tick: number, events: number[], tolerancePx = 6): number {
  let best = Math.round(tick)
  let bestDistance = tolerancePx
  for (const event of events) {
    const distance = Math.abs(tickToX(scale, event) - tickToX(scale, tick))
    if (distance <= bestDistance) {
      best = event
      bestDistance = distance
    }
  }
  return best
}

/** Gridline spacing in seconds: the smallest step that leaves room for a label. */
export function gridStep(scale: Scale, minPx = 55): number {
  return [0.25, 0.5, 1, 2, 5, 10, 30].find(step => step * scale.pps >= minPx) ?? 60
}
