import { describe, expect, it } from 'vitest'

import { documentBuffs, insertAt, namedValues, referenceTo, shortFormula, usedValues } from './named'
import type { NamedValue } from './named'

const champion = {
  passive: { values: { PassiveDamage: '10' }, buffs: [{ name: 'hunted' }] },
  q: { values: { BaseDamage: '60/90/120', TotalDamage: 'BaseDamage + ad' }, buffs: [] },
  w: { values: { BaseDamage: '20' }, pets: [{ name: 'tibbers', passive: { buffs: [{ name: 'enraged' }] } }] },
  e: { values: {} },
  r: { values: {} },
  extra_abilities: [{ values: { TakedownDamage: '70' }, buffs: [{ name: 'cougar_form' }] }],
}

describe('namedValues', () => {
  it('gives a champion’s values their slot, extra abilities as x1, x2, …', () => {
    const slots = namedValues('champion', champion).map(value => `${value.slot}.${value.name}`)
    expect(slots).toEqual(['passive.PassiveDamage', 'q.BaseDamage', 'q.TotalDamage', 'w.BaseDamage', 'x1.TakedownDamage'])
  })

  it('shares an item’s values, without a slot', () => {
    expect(namedValues('item', { values: { SpellbladeDamage: '1' } })).toEqual(
      [{ slot: null, name: 'SpellbladeDamage', formula: '1' }])
  })

  it('reads a rune’s passive and a summoner spell’s ability', () => {
    expect(namedValues('rune', { passive: { values: { Damage: '5' } } })[0]?.name).toBe('Damage')
    expect(namedValues('summonerspell', { ability: { values: { Heal: '80' } } })[0]?.name).toBe('Heal')
  })

  it('has nothing before the document is loaded', () => {
    expect(namedValues('champion', null)).toEqual([])
  })
})

describe('referenceTo', () => {
  const qDamage: NamedValue = { slot: 'q', name: 'BaseDamage', formula: '' }

  it('is bare in its own container and prefixed elsewhere', () => {
    expect(referenceTo(qDamage, 'q')).toBe('BaseDamage')
    expect(referenceTo(qDamage, 'w')).toBe('q.BaseDamage')
    expect(referenceTo(qDamage, null)).toBe('q.BaseDamage')
  })

  it('is always bare for shared values', () => {
    expect(referenceTo({ slot: null, name: 'SpellbladeDamage', formula: '' }, null)).toBe('SpellbladeDamage')
  })
})

describe('usedValues', () => {
  const values = namedValues('champion', champion)
  const names = (formula: string, from: string | null) => usedValues(formula, values, from).map(v => `${v.slot}.${v.name}`)

  it('finds bare names in the own container and prefixed ones in others', () => {
    expect(names('BaseDamage + 0.5 * w.BaseDamage', 'q')).toEqual(['q.BaseDamage', 'w.BaseDamage'])
    expect(names('BaseDamage', 'w')).toEqual(['w.BaseDamage'])
  })

  it('ignores numbers, stats and unknown names, and lists each value once', () => {
    expect(names('1e5 + ad * 0.5 + TotalDamage + TotalDamage + Unknown', 'q')).toEqual(['q.TotalDamage'])
  })

  it('reads shared values only bare', () => {
    const shared = [{ slot: null, name: 'Damage', formula: '5' }]
    expect(usedValues('Damage + q.Damage', shared, null)).toEqual(shared)
  })
})

describe('documentBuffs', () => {
  it('collects the buffs of every container and pet passive, sorted', () => {
    expect(documentBuffs(champion)).toEqual(['cougar_form', 'enraged', 'hunted'])
  })

  it('skips buffs without a name yet', () => {
    expect(documentBuffs({ q: { buffs: [{ name: '' }] } })).toEqual([])
  })
})

describe('insertAt', () => {
  it('replaces the selection and puts the caret after the insert', () => {
    expect(insertAt('a + b', 4, 5, 'BaseDamage')).toEqual({ value: 'a + BaseDamage', caret: 14 })
    expect(insertAt('', 0, 0, 'x')).toEqual({ value: 'x', caret: 1 })
  })
})

describe('shortFormula', () => {
  it('shows a per-level table by its first and last value, with short decimals', () => {
    const levels = Array.from({ length: 18 }, (_, i) => 0.2 + i * 0.017647058824).join(', ')
    expect(shortFormula(`by_level(0.2, ${levels}, 0.5) * ap`)).toBe('by_level(0.2 … 0.5) * ap')
    expect(shortFormula('by_level(0.217647058824, 1.5) + 0.333333333333')).toBe('by_level(0.2176, 1.5) + 0.3333')
  })

  it('keeps short formulas and per-rank values', () => {
    expect(shortFormula('by_rank(10, 20, 30, 40, 50) + 0.65 * ap')).toBe('by_rank(10, 20, 30, 40, 50) + 0.65 * ap')
  })
})
