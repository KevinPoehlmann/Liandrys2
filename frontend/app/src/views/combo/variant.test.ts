import { describe, expect, it } from 'vitest'
import { type Catalog, newAction, newVariant, moveAction, removeAction, toRequest } from './variant'

const catalog: Catalog = {
  champions: [{ _id: 'c-annie', champion_id: '1' }, { _id: 'c-aatrox', champion_id: '266' }],
  items: [{ _id: 'i-ludens', item_id: '6655' }],
  summonerspells: [{ _id: 's-flash', key: 'SummonerFlash' }],
  runes: [{ _id: 'r-shard-1', rune_id: 5008, row: 1 }, { _id: 'r-shard-2', rune_id: 5008, row: 2 }]
}

function annieVsAatrox() {
  const variant = newVariant('combo 1', '16.23.1')
  variant.builds.blue.championId = '1'
  variant.builds.red.championId = '266'
  return variant
}

describe('toRequest', () => {
  it('waits until both sides have a champion of the patch', () => {
    const variant = annieVsAatrox()
    variant.builds.red.championId = null
    expect(toRequest(variant, catalog)).toBeNull()
    variant.builds.red.championId = 'gone'
    expect(toRequest(variant, catalog)).toBeNull()
  })

  it('looks up the patch ids by stable keys, keeping empty slots in place', () => {
    const variant = annieVsAatrox()
    variant.builds.blue.items = [null, '6655', 'removed']
    variant.builds.blue.summonerspells = [null, 'SummonerFlash']
    variant.builds.blue.runes = [{ runeId: 5008, row: 2 }]
    const setup = toRequest(variant, catalog)!.request.blue
    expect(setup.champion_id).toBe('c-annie')
    expect(setup.items).toEqual([null, 'i-ludens', null])
    expect(setup.summonerspells).toEqual([null, 's-flash'])
    expect(setup.runes).toEqual(['r-shard-2'])
  })

  it('sends the dummy with its settings and items only, keeping the champion build for a switch back', () => {
    const variant = annieVsAatrox()
    const red = variant.builds.red
    Object.assign(red, { championId: null, dummy: { bonusHealth: 2000, bonusResistances: 50 }, level: 9 })
    red.items = ['6655']
    red.runes = [{ runeId: 5008, row: 2 }]
    red.summonerspells = ['SummonerFlash', null]
    const setup = toRequest(variant, catalog)!.request.red
    expect(setup).toEqual({
      dummy: { bonus_health: 2000, bonus_resistances: 50 }, level: 1, ability_points: { q: 0, w: 0, e: 0, r: 0 },
      items: ['i-ludens'], role_quest: null, summonerspells: [], runes: [], scenario: {}
    })
  })

  it('concatenates the lanes and remembers which action each combo entry is', () => {
    const variant = annieVsAatrox()
    const q = newAction('q')
    const ba = newAction('ba')
    const e = newAction('e')
    variant.lanes.blue.push(q, ba)
    variant.lanes.red.push(e)
    const { request, refs } = toRequest(variant, catalog)!
    expect(request.combo.map(a => [a.actor, a.target, a.action_type])).toEqual([
      ['blue', 'red', 'q'], ['blue', 'red', 'ba'], ['red', 'blue', 'e']
    ])
    expect(refs).toEqual([
      { side: 'blue', actionId: q.id }, { side: 'blue', actionId: ba.id }, { side: 'red', actionId: e.id }
    ])
  })
})

describe('lane editing', () => {
  it('moves an action within its lane and stops at the ends', () => {
    const lane = [newAction('q'), newAction('w'), newAction('e')]
    const [q, w, e] = lane
    moveAction(lane, q.id, 1)
    expect(lane).toEqual([w, q, e])
    moveAction(lane, w.id, -1)
    expect(lane).toEqual([w, q, e])
  })

  it('removes an action by id', () => {
    const lane = [newAction('q'), newAction('w')]
    removeAction(lane, lane[0].id)
    expect(lane.map(a => a.slot)).toEqual(['w'])
  })
})
