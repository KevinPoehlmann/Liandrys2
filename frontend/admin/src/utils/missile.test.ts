import { describe, expect, it } from 'vitest'

import { missileChoices } from './missile'

describe('missileChoices', () => {
  it('labels each missile with its flight, sorted by name', () => {
    const document = {
      missiles: {
        AhriQMissile: { movement: 'AcceleratingMovement', speed: 2500, acceleration: -3200, min_speed: 400, max_speed: 2500 },
        AhriEMissile: { movement: 'FixedSpeedMovement', speed: 1550 },
        AhriWMissile: { movement: 'CircleMovement' },
        JinxEHit: { movement: 'FixedTimeMovement', travel_time: 0.4 },
      },
    }
    expect(missileChoices(document)).toEqual([
      { name: 'AhriEMissile', label: 'AhriEMissile · 1550 units/s' },
      { name: 'AhriQMissile', label: 'AhriQMissile · 2500 → 400 units/s at -3200/s²' },
      { name: 'AhriWMissile', label: 'AhriWMissile · CircleMovement, not simulated' },
      { name: 'JinxEHit', label: 'JinxEHit · 0.4 s at any distance' },
    ])
  })

  it('is empty for documents without missiles (items, runes)', () => {
    expect(missileChoices({ name: 'Lich Bane' })).toEqual([])
    expect(missileChoices(null)).toEqual([])
  })
})
