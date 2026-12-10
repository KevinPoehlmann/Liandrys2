import { describe, expect, it } from 'vitest'
import { BASE_PPS, MAX_PPS, computeScale, snapTick, tickToX, xToTick, zoomAround } from './scale'

describe('computeScale', () => {
  it('stretches a short fight over the viewport', () => {
    const scale = computeScale(30, 1000, null)
    expect(scale.pps).toBeCloseTo(1000 / 3)
    expect(scale.width).toBeCloseTo(1000)
  })

  it('keeps a minimum width per second for a long fight, so it scrolls', () => {
    const scale = computeScale(1000, 1000, null)
    expect(scale.pps).toBe(BASE_PPS)
    expect(scale.width).toBeGreaterThan(1000)
  })

  it('lets the zoom go from fitting the whole fight up to the maximum', () => {
    const long = computeScale(1000, 1000, 1)
    expect(long.pps).toBeCloseTo(long.fit)
    expect(computeScale(1000, 1000, 10_000).pps).toBe(MAX_PPS)
  })
})

describe('zoomAround', () => {
  it('keeps the moment under the cursor in place', () => {
    const scale = computeScale(1000, 1000, null)
    const before = xToTick(scale, 300 + 250)
    const { zoom, scrollLeft } = zoomAround(scale, 2, 250, 300)
    const after = computeScale(1000, 1000, zoom)
    expect(xToTick(after, scrollLeft + 250)).toBeCloseTo(before)
  })
})

describe('snapTick', () => {
  const scale = computeScale(100, 1000, 300)

  it('rounds to whole ticks', () => {
    expect(snapTick(scale, 40.4, [])).toBe(40)
  })

  it('pulls to an event that is close on screen', () => {
    const nearby = 40 + 4 / tickToX(scale, 1)  // 4 px away
    expect(snapTick(scale, nearby, [40, 60])).toBe(40)
    expect(snapTick(scale, 50, [40, 60])).toBe(50)
  })
})
