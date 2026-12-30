import { describe, expect, it } from 'vitest'
import type { EffectResult, SimulationResponse } from './api'
import { OTHER, areaPaths, colorEntries, tiles, totalOnly, valueTicks } from './chart'
import { MITIGATED, stack } from './series'

const entry = (key: string, value = 10, tick = 1) => ({ tick, key, value })

describe('totalOnly', () => {
  it('draws everything as one part, only what was mitigated apart', () => {
    const { entries, colors } = totalOnly([entry('Q'), entry('Ignite'), entry(MITIGATED)])
    expect(stack(entries).keys).toEqual(['Total', MITIGATED])
    expect(colors.Total).toBe('var(--series-true)')
  })
})

describe('colorEntries', () => {
  it('gives abilities fixed colors, whatever else is in the combo', () => {
    const { colors } = colorEntries([entry('R'), entry('Q')], 'ability')
    expect(colors).toEqual({ R: 'var(--series-6)', Q: 'var(--series-3)' })
  })

  it('shares two slots among the biggest other sources and folds the rest', () => {
    const { entries, colors } = colorEntries([entry('Ignite', 5), entry('Liandry', 50), entry('Electrocute', 30)], 'ability')
    expect(entries.map(e => e.key)).toEqual([OTHER, 'Liandry', 'Electrocute'])
    expect(colors).toEqual({ [OTHER]: 'var(--series-other)', Liandry: 'var(--series-7)', Electrocute: 'var(--series-8)' })
  })

  it('colors damage types like the game and hatches what was mitigated', () => {
    const { colors } = colorEntries([entry('Magic'), entry('True'), entry(MITIGATED)], 'type')
    expect(colors).toEqual({ Magic: 'var(--series-1)', True: 'var(--series-true)', [MITIGATED]: 'url(#mitigated)' })
  })
})

describe('areaPaths', () => {
  it('stacks step areas and runs the last step to the end', () => {
    const s = stack([entry('Q', 100, 10), entry('BA', 30, 20)])
    const [q, ba] = areaPaths(s, 40, t => t, v => -v)
    expect(q).toBe('M0,0H10V-100H20V-100H40V-100V0H20V0H10V0H0V0Z')
    expect(ba).toBe('M0,0H10V-100H20V-130H40V-130V-100H20V-100H10V0H0V0Z')
  })
})

describe('valueTicks', () => {
  it('picks round steps', () => {
    expect(valueTicks(930)).toEqual([0, 250, 500, 750, 1000])
    expect(valueTicks(0)).toEqual([0, 0.25, 0.5, 0.75, 1])
  })
})

describe('tiles', () => {
  const damage = (values: Partial<EffectResult>): EffectResult => ({
    source: 'q', actor: 'blue', target: 'red', type_: 'Damage', value: 300, raw: 400, mitigated: 100, overheal: 0,
    damage_sub_type: 'Magic', origin: { kind: 'ability', name: 'Q', buff: null }, cast: 0, ...values
  })
  const response = {
    tick_rate: 1 / 0.033, deaths: { red: 30 },
    // Blue's combo ends at tick 20; its last hit lands after it (a burn) and still counts in the DPS.
    actions: [{ actor: 'blue', end: 20, channel_end: null, dash_end: null }],
    effect_list: [{ tick: 10, result: [damage({})] }, { tick: 30, result: [damage({ value: 600 })] }],
    stats: [{ actor: 'blue', tick: 0, current_hp: 640.4, current_resource: 0, shield: 0, stats: { hp: 700 } }]
  } as unknown as SimulationResponse
  const names = { blue: 'Annie', red: 'Aatrox' }

  it('sums the damage dealt and names the death', () => {
    const shown = tiles(response, { actor: 'blue', mode: 'dealt', group: 'ability', mitigated: false }, names)
    expect(shown.map(t => t.value)).toEqual(['900', '1,364', '0.99 s', '0.99 s'])
    expect(shown[3].label).toBe('Aatrox dies')
  })

  it('shows the health left of a survivor', () => {
    const shown = tiles(response, { actor: 'red', mode: 'dealt', group: 'ability', mitigated: false }, names)
    expect([shown[3].value, shown[3].label]).toEqual(['640 / 700', 'Annie survives'])
  })

  it('counts what was mitigated even with the layer off', () => {
    const shown = tiles(response, { actor: 'red', mode: 'taken', group: 'ability', mitigated: false }, names)
    expect(shown[1].value).toBe('200')
  })

  it('names a pet victim and its death, without a health left', () => {
    const toPet = { ...response, deaths: { 'red.tibbers': 10 } } as SimulationResponse
    const dead = tiles(toPet, { actor: 'red.tibbers', mode: 'taken', group: 'ability', mitigated: false }, names)
    expect([dead[3].value, dead[3].label]).toEqual(['0.33 s', 'Tibbers dies'])
    const alive = tiles(response, { actor: 'blue.tibbers', mode: 'taken', group: 'ability', mitigated: false }, names)
    expect([alive[3].value, alive[3].label]).toEqual(['—', 'Tibbers survives'])
  })
})
