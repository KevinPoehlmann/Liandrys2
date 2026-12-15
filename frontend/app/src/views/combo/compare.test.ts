import { describe, expect, it } from 'vitest'
import type { EffectResult, SimulationResponse } from './api'
import { type ComparedFight, comparisonLines, comparisonRows } from './compare'
import type { ChartOptions } from './series'

function response(...hits: [number, number][]): SimulationResponse {
  return {
    effect_list: hits.map(([tick, value]) => ({
      tick,
      result: [{
        source: 'q', actor: 'blue', target: 'red', type_: 'Damage', value, raw: value, mitigated: 0, overheal: 0,
        damage_sub_type: 'Magic', origin: { kind: 'ability', name: 'Q', buff: null }, cast: 0
      } as EffectResult]
    })),
    actions: [], deaths: {}, stats: []
  } as unknown as SimulationResponse
}

const fight = (key: string, values: Partial<ComparedFight> = {}): ComparedFight =>
  ({ key, name: key, icon: null, active: false, response: response([10, 100]), error: null, ...values })

const dealt: ChartOptions = { actor: 'blue', mode: 'dealt', group: 'ability', mitigated: false }
const names = { blue: 'Annie', red: 'Aatrox' }

describe('comparisonLines', () => {
  it('draws a total line for every other fight that has an answer, each with its own dash', () => {
    const fights = [fight('a', { active: true }), fight('b'), fight('c', { response: null, error: 'boom' }), fight('d')]
    const lines = comparisonLines(fights, dealt, 'blue')
    expect(lines.map(l => l.key)).toEqual(['b', 'd'])
    expect(lines[0].line).toEqual({ ticks: [0, 10], totals: [0, 100] })
    expect(lines[0].dash).not.toBe(lines[1].dash)
  })

  it('names the line by the opponent\'s fight when the chart shows the other side', () => {
    expect(comparisonLines([fight('a', { active: true }), fight('Annie 2')], dealt, 'red')[0].name).toBe('vs Annie 2')
  })
})

describe('comparisonRows', () => {
  it('lists every fight with its tiles, or why it has none', () => {
    const rows = comparisonRows([fight('a', { active: true }), fight('b', { response: null, error: 'boom' }),
      fight('c', { response: null })], dealt, names)
    expect(rows[0].tiles?.[0]).toEqual({ value: '100', label: 'damage to Aatrox' })
    expect(rows.map(r => r.note)).toEqual([null, 'boom', 'running…'])
    expect(rows.map(r => r.active)).toEqual([true, false, false])
  })
})
