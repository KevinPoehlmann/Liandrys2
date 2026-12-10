import { describe, expect, it } from 'vitest'
import type { EffectResult, SimulationResponse } from './api'
import { MITIGATED, chartEntries, indexAt, stack } from './series'

function effect(values: Partial<EffectResult>): EffectResult {
  return {
    source: 'q', actor: 'blue', target: 'red', type_: 'Damage', value: 100, raw: 130, mitigated: 30, overheal: 0,
    damage_sub_type: 'Magic', origin: { kind: 'ability', name: 'Q', buff: null }, cast: 0, ...values
  }
}

const response = {
  effect_list: [
    { tick: 10, result: [effect({})] },
    { tick: 20, result: [effect({ actor: 'blue.tibbers', source: 'passive', damage_sub_type: 'Physical',
      origin: { kind: 'attack', name: 'BA', buff: null } })] },
    { tick: 25, result: [effect({ actor: 'red', target: 'blue', value: 50, mitigated: 10, origin: { kind: 'attack', name: 'BA', buff: null } })] },
    { tick: 30, result: [effect({ type_: 'Shield', target: 'blue', value: 40, mitigated: 0 }),
      effect({ type_: 'Heal', actor: 'red', target: 'red', value: 0 })] }
  ]
} as SimulationResponse

describe('chartEntries', () => {
  it('counts a pet’s damage for its owner and names it', () => {
    const entries = chartEntries(response, { side: 'blue', mode: 'dealt', group: 'ability', mitigated: false })
    expect(entries).toEqual([{ tick: 10, key: 'Q', value: 100 }, { tick: 20, key: 'tibbers BA', value: 100 }])
  })

  it('groups by damage type', () => {
    const entries = chartEntries(response, { side: 'blue', mode: 'dealt', group: 'type', mitigated: false })
    expect(entries.map(e => e.key)).toEqual(['Magic', 'Physical'])
  })

  it('adds what was mitigated to the damage taken', () => {
    const entries = chartEntries(response, { side: 'blue', mode: 'taken', group: 'ability', mitigated: true })
    expect(entries).toEqual([{ tick: 25, key: 'BA', value: 50 }, { tick: 25, key: MITIGATED, value: 10 }])
  })

  it('shows healing and shields the side received, without empty heals', () => {
    expect(chartEntries(response, { side: 'blue', mode: 'healing', group: 'ability', mitigated: false }))
      .toEqual([{ tick: 30, key: 'Q shield', value: 40 }])
    expect(chartEntries(response, { side: 'red', mode: 'healing', group: 'ability', mitigated: false })).toEqual([])
  })
})

describe('stack', () => {
  const result = stack([
    { tick: 10, key: 'Q', value: 100 }, { tick: 20, key: 'BA', value: 30 },
    { tick: 20, key: MITIGATED, value: 500 }, { tick: 30, key: 'Q', value: 50 }
  ])

  it('puts the biggest source at the bottom and Mitigated on top', () => {
    expect(result.keys).toEqual(['Q', 'BA', MITIGATED])
  })

  it('gives running totals per key, the total without Mitigated', () => {
    expect(result.ticks).toEqual([0, 10, 20, 30])
    expect(result.cumulative[0]).toEqual([0, 100, 100, 150])
    expect(result.totals).toEqual([0, 100, 130, 180])
  })

  it('finds the last change before the crosshair', () => {
    expect(indexAt(result, 25)).toBe(2)
    expect(indexAt(result, 5)).toBe(0)
  })
})
