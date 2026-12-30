import { describe, expect, it } from 'vitest'
import type { BaseStats, EffectResult, MainStats, SimulationResponse, StatSnapshot } from './api'
import { healthLine, panelStats, snapshotAt, statEntries } from './stats'

const STATS: MainStats = {
  hp: 1000, hp_regen: 5, resource: 'mana', resource_max: 400, resource_regen: 8, ad: 60, ap: 0, armor: 40, mr: 32,
  attack_speed: 0.658, bonus_attack_speed: 0.1, ability_haste: 0, crit_chance: 0, move_speed: 335, heal_and_shield_power: 0,
  lethality: 0, armor_pen_percent: 0, magic_pen: 0, magic_pen_percent: 0, life_steal: 0, omnivamp: 0, attack_range: 550, tenacity: 0
}

const snapshot = (actor: string, tick: number, current_hp: number, shield = 0): StatSnapshot =>
  ({ actor, tick, current_hp, current_resource: 400, shield, stats: STATS })

const hit = (value: number, target = 'red'): EffectResult => ({
  source: 'q', actor: 'blue', target, type_: 'Damage', value, raw: value, mitigated: 0, overheal: 0,
  damage_sub_type: 'Magic', origin: null, cast: 0
})

const response = {
  stats: [snapshot('blue', 0, 1000), snapshot('blue', 30, 900),
    snapshot('red', 0, 1000), snapshot('red', 10, 800, 50), snapshot('red', 16, 810, 50), snapshot('red', 20, 610)],
  effect_list: [{ tick: 10, result: [hit(200)] }, { tick: 20, result: [hit(200), hit(99, 'red.tibbers')] }]
} as unknown as SimulationResponse

describe('snapshotAt', () => {
  it('takes the last snapshot at or before the tick, of that side', () => {
    expect(snapshotAt(response, 'red', 15)?.tick).toBe(10)
    expect(snapshotAt(response, 'red', 16)?.tick).toBe(16)
    expect(snapshotAt(response, 'blue', 100)?.current_hp).toBe(900)
  })

  it('has nothing without snapshots', () => {
    expect(snapshotAt({ ...response, stats: [] }, 'red', 5)).toBeNull()
  })
})

describe('healthLine', () => {
  it('adds the damage taken so far, so only healing and regeneration move it', () => {
    const line = healthLine(response, 'red')!
    expect(line.ticks).toEqual([0, 10, 16, 20])
    expect(line.health).toEqual([1000, 1000, 1010, 1010])  // only the regeneration at 16
    expect(line.shield).toEqual([1000, 1050, 1060, 1010])  // the second hit used the shield up
  })
})

describe('statEntries', () => {
  it('shows health, shield and resource, and hides penetration that is zero', () => {
    const entries = statEntries(snapshot('red', 10, 800, 50))
    expect(entries.slice(0, 3).map(e => `${e.label} ${e.value}`)).toEqual(['Health 800 / 1,000', 'Shield 50', 'Mana 400 / 400'])
    expect(entries.map(e => e.label)).not.toContain('Lethality')
  })

  it('shows percentages for fractions', () => {
    const entries = statEntries({ ...snapshot('red', 0, 1000), stats: { ...STATS, crit_chance: 0.25, magic_pen_percent: 0.4 } })
    expect(entries.filter(e => e.value.endsWith('%')).map(e => e.value)).toEqual(['25%', '40%'])
  })
})

describe('panelStats', () => {
  const BASE: BaseStats = {
    hp: 900, hp_regen: 1.2, resource_max: 400, resource_regen: 1.6, ad: 54.6, armor: 40, mr: 32, attack_speed: 0.625,
    move_speed: 335, attack_range: 550
  }
  const find = (stats: MainStats, key: string) => panelStats(stats, BASE).flat().find(s => s.key === key)

  it('splits a stat with a base into base and bonus, as formulas read them', () => {
    expect(find(STATS, 'ad')).toMatchObject({ value: '60', detail: '54.6 base + 5.4 bonus' })
    expect(find(STATS, 'hp')?.detail).toBe('900 base + 100 bonus')
    expect(find(STATS, 'ap')?.detail).toBeNull()
  })

  it('shows attack speed with its bonus as a percentage', () => {
    expect(find(STATS, 'as')).toMatchObject({ value: '0.658', detail: '0.625 base, 10% bonus attack speed' })
  })

  it('shows regeneration per 5 seconds like the game', () => {
    expect(find(STATS, 'hpregen')).toMatchObject({ value: '25', detail: '6 base + 19 bonus' })
  })

  it('names the resource and leaves it out without one', () => {
    expect(find({ ...STATS, resource: 'energy' }, 'mana')?.label).toBe('Energy')
    expect(find({ ...STATS, resource: 'none' }, 'mana')).toBeUndefined()
    expect(find({ ...STATS, resource: 'none' }, 'manaregen')).toBeUndefined()
  })
})
