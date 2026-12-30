import { describe, expect, it } from 'vitest'
import type { EffectResult, SimulationResponse } from './api'
import { MITIGATED, actorName, chartActors, chartEntries, chartVictim, deathsOf, indexAt, keyRank, keySources, stack } from './series'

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
    const entries = chartEntries(response, { actor: 'blue', mode: 'dealt', group: 'ability', mitigated: false })
    expect(entries).toEqual([{ tick: 10, key: 'Q', value: 100 }, { tick: 20, key: 'tibbers BA', value: 100 }])
  })

  it('groups by damage type', () => {
    const entries = chartEntries(response, { actor: 'blue', mode: 'dealt', group: 'type', mitigated: false })
    expect(entries.map(e => e.key)).toEqual(['Magic', 'Physical'])
  })

  it('adds what was mitigated to the damage taken', () => {
    const entries = chartEntries(response, { actor: 'blue', mode: 'taken', group: 'ability', mitigated: true })
    expect(entries).toEqual([{ tick: 25, key: 'BA', value: 50 }, { tick: 25, key: MITIGATED, value: 10 }])
  })

  it('shows healing and shields the side received, without empty heals', () => {
    expect(chartEntries(response, { actor: 'blue', mode: 'healing', group: 'ability', mitigated: false }))
      .toEqual([{ tick: 30, key: 'Q shield', value: 40 }])
    expect(chartEntries(response, { actor: 'red', mode: 'healing', group: 'ability', mitigated: false })).toEqual([])
  })
})

describe('keySources', () => {
  it('keeps both sides apart and knows pets and shields', () => {
    const sources = keySources(response)
    expect(sources['tibbers BA'].blue).toMatchObject({ pet: 'Tibbers', shield: false, origin: { kind: 'attack' } })
    expect(sources['Q shield'].blue).toMatchObject({ pet: null, shield: true, origin: { name: 'Q' } })
    expect(sources['BA'].red).toMatchObject({ side: 'red' })
    expect(sources['BA'].blue).toBeUndefined()
  })
})

describe('pets as actors', () => {
  const pets = {
    deaths: { 'red.ghoul': 40, 'red.ghoul#2': 35, red: 50 },
    effect_list: [
      { tick: 10, result: [effect({ actor: 'blue.tibbers', target: 'red.ghoul#2', value: 80 })] },
      { tick: 20, result: [effect({ actor: 'red.ghoul', target: 'blue', value: 30 })] },
      { tick: 30, result: [effect({ actor: 'blue.tibbers', value: 60 }), effect({ actor: 'blue', value: 100 })] },
      { tick: 35, result: [effect({ type_: 'Shield', target: 'blue.tibbers', value: 40, mitigated: 0 })] }
    ]
  } as unknown as SimulationResponse
  const options = (actor: string, mode: 'dealt' | 'taken' | 'healing') => ({ actor, mode, group: 'ability' as const, mitigated: false })

  it('lists each champion followed by its pets, all instances as one', () => {
    expect(chartActors(pets)).toEqual(['blue', 'blue.tibbers', 'red', 'red.ghoul'])
    expect(actorName('red.ghoul', { blue: 'Annie', red: 'Yorick' })).toBe('Ghoul')
    expect(actorName('red', { blue: 'Annie', red: 'Yorick' })).toBe('Yorick')
  })

  it('counts only damage to the other champion as dealt, a champion’s with its pets', () => {
    expect(chartEntries(pets, options('blue', 'dealt')).map(e => [e.key, e.value]))
      .toEqual([['tibbers Q', 60], ['Q', 100]])
    expect(chartEntries(pets, options('blue.tibbers', 'dealt')).map(e => e.value)).toEqual([60])
  })

  it('keeps what a pet took or received apart from its champion', () => {
    expect(chartEntries(pets, options('red.ghoul', 'taken')).map(e => e.value)).toEqual([80])
    expect(chartEntries(pets, options('red', 'taken')).map(e => e.value)).toEqual([60, 100])
    expect(chartEntries(pets, options('blue', 'healing'))).toEqual([])
    expect(chartEntries(pets, options('blue.tibbers', 'healing'))).toEqual([{ tick: 35, key: 'Q shield', value: 40 }])
  })

  it('finds the victim and the deaths of all its instances', () => {
    expect(chartVictim(options('blue.tibbers', 'dealt'))).toBe('red')
    expect(chartVictim(options('red.ghoul', 'taken'))).toBe('red.ghoul')
    expect(chartVictim(options('red', 'healing'))).toBeNull()
    expect(deathsOf(pets, 'red.ghoul')).toEqual([35, 40])
    expect(deathsOf(pets, 'red')).toEqual([50])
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

  it('follows a given order instead, Mitigated still on top', () => {
    const entries = ['Ignite', 'R', MITIGATED, 'tibbers BA', 'Sheen', 'Other', 'passive', 'BA'].map(key => ({ tick: 1, key, value: 10 }))
    const sources = keySources({ effect_list: [{ tick: 1, result: [
      effect({ origin: { kind: 'summoner', name: 'Ignite', buff: null } }), effect({ origin: { kind: 'item', name: 'Sheen', buff: null } }),
      effect({ actor: 'blue.tibbers', origin: { kind: 'attack', name: 'BA', buff: null } })
    ] }] })
    expect(stack(entries, key => keyRank(key, sources)).keys)
      .toEqual(['BA', 'passive', 'R', 'tibbers BA', 'Ignite', 'Sheen', 'Other', MITIGATED])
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
