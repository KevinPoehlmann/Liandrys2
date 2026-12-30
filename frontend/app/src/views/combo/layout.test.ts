import { describe, expect, it } from 'vitest'
import type { ActionTiming, SimulationResponse, StatusInterval } from './api'
import { delayFor, laneEvents, layoutLane, mergeStatuses, packRows } from './layout'
import { type ComboAction, type ComboRef, newAction } from './variant'

function timing(index: number | null, values: Partial<ActionTiming>): ActionTiming {
  return {
    index, actor: 'blue', action_type: 'q', stage: 0, cast: index ?? 99, earliest: 0, start: 0, end: 10,
    channel_end: null, dash_end: null, cooldown_ready: null, interrupted: false, ...values
  }
}

function stun(start: number, end: number): StatusInterval {
  return { bearer: 'blue', type_: 'Stun', start, end, strength: 0, source: 'red', origin: null }
}

function response(actions: ActionTiming[], statuses: StatusInterval[] = []): SimulationResponse {
  return {
    tick_rate: 30.3, damage: 0, ticks: 100, last_action_tick: 50, deaths: {}, effect_list: [], warnings: [],
    actions, statuses, buffs: [], stats: []
  }
}

function lane(...actions: ComboAction[]): { lane: ComboAction[]; refs: ComboRef[] } {
  return { lane: actions, refs: actions.map(a => ({ side: 'blue', actionId: a.id })) }
}

describe('layoutLane', () => {
  it('places blocks where they ran, the channel included', () => {
    const { lane: actions, refs } = lane(newAction('r'))
    const layout = layoutLane(response([timing(0, { action_type: 'r', start: 3, end: 5, channel_end: 40 })]), refs, actions, 'blue')
    expect(layout.blocks).toMatchObject([{ actionId: actions[0].id, slot: 'r', start: 3, castEnd: 5, end: 40 }])
  })

  it('draws the delay from the lane end it counts from', () => {
    const q = { ...newAction('q'), delay: 0.33 }  // 10 ticks
    const { lane: actions, refs } = lane(newAction('ba'), q)
    const layout = layoutLane(response([
      timing(0, { action_type: 'ba', start: 0, end: 12 }),
      timing(1, { earliest: 22, start: 22, end: 30 })
    ]), refs, actions, 'blue')
    expect(layout.gaps).toEqual([{ actionId: q.id, kind: 'delay', row: 0, from: 12, to: 22 }])
    expect(layout.blocks[1].anchor).toBe(12)
  })

  it('tells a cooldown wait from a CC wait and from other waiting', () => {
    const { lane: actions, refs } = lane(newAction('q'), newAction('q'), newAction('w'))
    const layout = layoutLane(response([
      timing(0, { start: 0, end: 5, cooldown_ready: 60 }),
      timing(1, { earliest: 5, start: 80, end: 85 }),
      timing(2, { action_type: 'w', earliest: 85, start: 95, end: 100 })
    ], [stun(50, 80)]), refs, actions, 'blue')
    expect(layout.gaps.map(g => [g.kind, g.from, g.to])).toEqual([
      ['cooldown', 5, 60], ['cc', 60, 80], ['waiting', 85, 95]
    ])
  })

  it('anchors only the first run of an attack that a CC cancelled and restarted', () => {
    const { lane: actions, refs } = lane(newAction('ba'))
    const layout = layoutLane(response([
      timing(0, { action_type: 'ba', cast: 1, start: 0, end: 10, interrupted: true }),
      timing(0, { action_type: 'ba', cast: 2, earliest: 30, start: 30, end: 40 })
    ]), refs, actions, 'blue')
    expect(layout.blocks.map(b => b.anchor)).toEqual([0, null])
    expect(layout.blocks.map(b => b.actionId)).toEqual([actions[0].id, actions[0].id])
  })

  it('puts an action during another cast in a second row, with its delay', () => {
    const detonation = { ...newAction('e'), delay: 0.33 }  // 10 ticks
    const { lane: actions, refs } = lane(newAction('e'), newAction('r'), detonation, newAction('ba'))
    const layout = layoutLane(response([
      timing(0, { action_type: 'e', start: 0, end: 8 }),
      timing(1, { action_type: 'r', earliest: 8, start: 8, end: 38 }),
      timing(2, { action_type: 'e', stage: 1, earliest: 18, start: 18, end: 18 }),
      timing(3, { action_type: 'ba', earliest: 38, start: 38, end: 45 })
    ]), refs, actions, 'blue')
    expect(layout.blocks.map(b => [b.row, b.stage, b.start])).toEqual([[0, 0, 0], [0, 0, 8], [1, 1, 18], [0, 0, 38]])
    expect(layout.gaps).toEqual([{ actionId: detonation.id, kind: 'delay', row: 1, from: 8, to: 18 }])
  })

  it('leaves out the other side and pets', () => {
    const { lane: actions, refs } = lane(newAction('q'))
    const layout = layoutLane(response([timing(0, {}), timing(null, { actor: 'red' })],
      [stun(0, 5), { ...stun(0, 5), bearer: 'blue.tibbers' }]), refs, actions, 'blue')
    expect(layout.blocks).toHaveLength(1)
    expect(layout.statuses).toHaveLength(1)
  })
})

describe('mergeStatuses', () => {
  const slow = (name: string, start: number, end: number | null): StatusInterval => ({
    bearer: 'blue', type_: 'Slow', start, end, strength: 0.3, source: 'red', origin: { kind: 'ability', name, buff: null }
  })
  const times = (statuses: StatusInterval[]) => mergeStatuses(statuses).map(s => [s.origin?.name, s.start, s.end])

  it('joins the refreshes of one ability, also when a shorter one comes later', () => {
    expect(times([slow('E', 0, 30), slow('E', 8, 38), slow('E', 38, 50), slow('E', 40, 45)])).toEqual([['E', 0, 50]])
    expect(times([slow('E', 0, 30), slow('E', 8, null), slow('E', 90, 95)])).toEqual([['E', 0, null]])
  })

  it('keeps a later slow, another ability and another status apart', () => {
    expect(times([slow('E', 0, 30), slow('Q', 10, 20), slow('E', 31, 40)])).toEqual([['E', 0, 30], ['Q', 10, 20], ['E', 31, 40]])
    expect(mergeStatuses([slow('E', 0, 30), { ...slow('E', 0, 30), type_: 'Stun' }])).toHaveLength(2)
  })

  it('leaves the response unchanged', () => {
    const first = slow('E', 0, 30)
    mergeStatuses([first, slow('E', 8, 38)])
    expect(first.end).toBe(30)
  })
})

describe('delayFor', () => {
  it('turns a target tick into a delay in whole ticks, never negative', () => {
    const { lane: actions, refs } = lane(newAction('q'))
    const [block] = layoutLane(response([timing(0, { earliest: 12, start: 12 })]), refs, actions, 'blue').blocks
    expect(delayFor(block, 22.4)).toBe(0.33)
    expect(delayFor(block, 3)).toBe(0)
  })
})

describe('laneEvents', () => {
  it('lists starts, ends, hits and CC in time order', () => {
    const { lane: actions, refs } = lane(newAction('q'))
    const data = response([timing(0, { start: 2, end: 8 })], [stun(20, 50)])
    data.effect_list = [{ tick: 14, result: [{
      source: 'q', actor: 'blue', target: 'red', type_: 'Damage', value: 80, raw: 100, mitigated: 20, overheal: 0,
      damage_sub_type: 'Magic', origin: { kind: 'ability', name: 'Q', buff: null }, cast: 0
    }] }]
    const events = laneEvents(layoutLane(data, refs, actions, 'blue'), data, 'blue')
    expect(events.map(e => `${e.tick} ${e.label}`)).toEqual([
      '2 Q starts', '8 Q cast time ends', '14 Q hits', '20 Stun starts', '50 Stun ends'
    ])
  })
})

describe('packRows', () => {
  it('puts overlapping bars in separate rows and reuses a row once it is free', () => {
    const rows = packRows([{ start: 0, end: 10 }, { start: 5, end: null }, { start: 10, end: 20 }, { start: 12, end: 14 }])
    expect(rows.map(r => r.row)).toEqual([0, 1, 0, 2])
  })
})
