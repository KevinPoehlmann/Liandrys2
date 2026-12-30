import { describe, expect, it } from 'vitest'
import type { ActionTiming, ContributionResponse, ContributionRun, EffectResult, ItemContribution, SimulationResponse, StatSnapshot } from './api'
import { TICK_SECONDS } from './api'
import { TOGETHER, WITHOUT_ITEMS, comboRate, itemStack, itemValues, totalLine } from './contribution'
import type { ChartOptions } from './series'

function hit(tick: number, value: number, values: Partial<EffectResult> = {}) {
  return {
    tick,
    result: [{
      source: 'q', actor: 'blue', target: 'red', type_: 'Damage', value, raw: value, mitigated: 20, overheal: 0,
      damage_sub_type: 'Magic', origin: { kind: 'ability', name: 'Q', buff: null }, cast: 0, ...values
    } as EffectResult]
  }
}

const hits = (...pairs: [number, number][]) => pairs.map(([tick, value]) => hit(tick, value))

// A combo of blue whose last action ends at `end` (in ticks; the channel's end when it has one).
function endingAt(end: number, channelEnd: number | null = null): ActionTiming[] {
  return [{ index: 0, actor: 'blue', action_type: 'q', stage: 0, cast: 0, earliest: 0, start: 0, end, channel_end: channelEnd,
    dash_end: null, cooldown_ready: null, interrupted: false }]
}

function run(effect_list = hits([10, 100]), end = 30, health_left: Record<string, number> = {},
             error: string | null = null): ContributionRun {
  return { effect_list, actions: endingAt(end), health_left, error: error ? { detail: error, code: 'invalid_combo', error_id: 'x' } : null }
}

function item(slot: 'i1' | 'i2' | 'i3', ...args: Parameters<typeof run>): ItemContribution {
  return { slot, item_id: `id_${slot}`, ...run(...args) }
}

const dps = (damage: number, end: number) => damage / (end * TICK_SECONDS)
const dealt: ChartOptions = { actor: 'blue', mode: 'dealt', group: 'item', mitigated: true }
const taken: ChartOptions = { ...dealt, actor: 'red', mode: 'taken' }
const endSnapshot = { actor: 'red', tick: 50, current_hp: 700, shield: 50 } as StatSnapshot
const whole = { effect_list: hits([10, 150], [40, 150]), actions: endingAt(30), stats: [endSnapshot] } as SimulationResponse
const gold = (id: string) => ({ id_i1: 3000, id_i2: 0, id_i3: 2500 })[id] ?? 0
const name = (slot: string) => `Item ${slot}`

describe('totalLine', () => {
  it('runs the total up from 0, without what was mitigated', () => {
    expect(totalLine(whole, taken)).toEqual({ ticks: [0, 10, 40], totals: [0, 150, 300] })
  })
})

describe('comboRate', () => {
  it('divides the whole fight’s damage by the time until the last action ends, a channel included', () => {
    // The hit at tick 40 lands after the combo (a burn): it counts, the time stays.
    expect(comboRate(whole, dealt)).toBeCloseTo(dps(300, 30))
    expect(comboRate({ ...whole, actions: endingAt(30, 60) }, dealt)).toBeCloseTo(dps(300, 60))
  })

  it('has no rate for a combo that takes no time', () => {
    expect(comboRate({ ...whole, actions: endingAt(0) }, dealt)).toBeNull()
  })
})

describe('itemValues', () => {
  it('is the DPS the combo loses without the item, best first, per 1000 gold', () => {
    const contribution = { items: [item('i1', hits([10, 200])), item('i3', hits([10, 150]))], without_items: null }

    const values = itemValues(whole, contribution, dealt, gold)

    expect(values.map(v => v.slot)).toEqual(['i3', 'i1'])
    expect(values[0].value).toBeCloseTo(dps(150, 30))
    expect(values[0].perThousandGold).toBeCloseTo((dps(150, 30) / 2500) * 1000)
  })

  it('counts the time an item saves', () => {
    // Without attack speed the same damage needs longer.
    const [value] = itemValues(whole, { items: [item('i1', hits([10, 150], [55, 150]), 60)], without_items: null }, dealt, gold)

    expect(value.value).toBeCloseTo(dps(300, 30) - dps(300, 60))
  })

  it('is the health and shield left at the end when taking damage', () => {
    const contribution = { items: [item('i1', hits([10, 150]), 30, { red: 350 })], without_items: null }

    expect(itemValues(whole, contribution, taken, gold)[0].value).toBe(400)
  })

  it('leaves the gold value open for a free item and keeps a failed run last', () => {
    const contribution = { items: [item('i3', [], 30, {}, 'Not enough mana'), item('i2', hits([10, 250]))], without_items: null }

    expect(itemValues(whole, contribution, dealt, gold).map(v => [v.slot, v.perThousandGold, v.error])).toEqual([
      ['i2', null, null], ['i3', null, 'Not enough mana']
    ])
  })
})

describe('itemStack', () => {
  const last = (stack: ReturnType<typeof itemStack>, key: string) => {
    const values = stack!.stack.cumulative[stack!.stack.keys.indexOf(key)]
    return values[values.length - 1]
  }

  it('splits what the items add in proportion to their DPS, so the parts add up', () => {
    // Together the items add 200 damage; alone 100 and 50 (synergy), so 2:1.
    const contribution: ContributionResponse = {
      items: [item('i1', hits([10, 100], [40, 100])), item('i3', hits([10, 150], [40, 100]))],
      without_items: run(hits([10, 50], [40, 50]))
    }

    const stack = itemStack(whole, contribution, dealt, name)!

    expect(stack.stack.keys).toEqual([WITHOUT_ITEMS, 'Item i1', 'Item i3'])
    expect(last(stack, WITHOUT_ITEMS)).toBe(100)
    expect([last(stack, 'Item i1'), last(stack, 'Item i3')].map(v => v.toFixed(6))).toEqual([(400 / 3).toFixed(6), (200 / 3).toFixed(6)])
    expect(stack.rates['Item i1'] + stack.rates['Item i3'] + stack.rates[WITHOUT_ITEMS]).toBeCloseTo(dps(300, 30))
    expect(stack.rates['Item i1'] / stack.rates['Item i3']).toBeCloseTo(2)
    expect(stack.slots).toEqual({ 'Item i1': 'i1', 'Item i3': 'i3' })
  })

  it('shows what the items give only together on its own', () => {
    const contribution = { items: [item('i1', hits([10, 150], [40, 150]))], without_items: run(hits([10, 100])) }

    const stack = itemStack(whole, contribution, dealt, name)!

    expect(last(stack, TOGETHER)).toBe(200)
    expect(stack.rates[TOGETHER]).toBeCloseTo(dps(200, 30))
  })

  it('needs the run without items', () => {
    const failed = { items: [item('i1')], without_items: run([], 30, {}, 'Not enough mana') }

    expect(itemStack(whole, failed, dealt, name)).toBeNull()
  })
})
