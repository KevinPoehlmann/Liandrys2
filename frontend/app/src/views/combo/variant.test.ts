import { describe, expect, it } from 'vitest'
import {
  type Catalog, activeFightKey, activeVariant, comparedSide, duplicateVariant, fightKeyFor, fightsOf, moveAction, newAction, newState,
  removeAction, removeVariant, setVariantPatch, toRequest, toSetupRequest, variantLabels
} from './variant'

const catalog: Catalog = {
  champions: [{ _id: 'c-annie', champion_id: '1' }, { _id: 'c-aatrox', champion_id: '266' }],
  items: [{ _id: 'i-ludens', item_id: '6655' }],
  summonerspells: [{ _id: 's-flash', key: 'SummonerFlash' }],
  runes: [{ _id: 'r-shard-1', rune_id: 5008, row: 1 }, { _id: 'r-shard-2', rune_id: 5008, row: 2 }]
}

function annieVsAatrox() {
  const state = newState('16.23.1')
  state.variants.blue[0].build.championId = '1'
  state.variants.red[0].build.championId = '266'
  return state
}

const onlyFight = () => fightsOf(annieVsAatrox())[0]

describe('toSetupRequest', () => {
  it('lets a target dummy with the items stand in for a champion that isn\'t picked', () => {
    const variant = onlyFight()
    variant.builds.red.championId = null
    const { blue, red } = toSetupRequest(variant, catalog)
    expect(blue).toHaveProperty('champion_id')
    expect(red).toMatchObject({ dummy: { bonus_health: 0, bonus_resistances: 0 }, level: 1 })
  })
})

describe('toRequest', () => {
  it('waits until both sides have a champion of the patch', () => {
    const variant = onlyFight()
    variant.builds.red.championId = null
    expect(toRequest(variant, catalog)).toBeNull()
    variant.builds.red.championId = 'gone'
    expect(toRequest(variant, catalog)).toBeNull()
  })

  it('looks up the patch ids by stable keys, keeping empty slots in place', () => {
    const variant = onlyFight()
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
    const variant = onlyFight()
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
    const variant = onlyFight()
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

describe('variants', () => {
  const championName = (build: { championId: string | null }) => (build.championId === '1' ? 'Annie' : 'Aatrox')

  it('is one fight until a side gets a second variant, then one fight per variant against the same opponent', () => {
    const state = annieVsAatrox()
    expect(fightsOf(state)).toHaveLength(1)
    expect(comparedSide(state)).toBeNull()

    expect(duplicateVariant(state, 'blue')).toBe(true)
    const fights = fightsOf(state)
    expect(comparedSide(state)).toBe('blue')
    expect(fights).toHaveLength(2)
    expect(fights[0].builds.red).toBe(fights[1].builds.red)
    expect(fights[0].builds.blue).not.toBe(fights[1].builds.blue)
    expect(activeFightKey(state)).toBe(fights[1].key)
  })

  it('copies the build and lane with new action ids, so the copy is edited on its own', () => {
    const state = annieVsAatrox()
    state.variants.blue[0].lane.push(newAction('q'))
    duplicateVariant(state, 'blue')
    const [original, copy] = state.variants.blue
    expect(copy.lane[0].id).not.toBe(original.lane[0].id)
    copy.build.level = 11
    expect(original.build.level).toBe(1)
  })

  it('refuses a second compared side and a third variant', () => {
    const state = annieVsAatrox()
    duplicateVariant(state, 'blue')
    expect(duplicateVariant(state, 'red')).toBe(false)
    expect(state.variants.red).toHaveLength(1)
    expect(duplicateVariant(state, 'blue')).toBe(false)
    expect(state.variants.blue).toHaveLength(2)
  })

  it('runs each variant in its own fight and the opponent in the shown one', () => {
    const state = annieVsAatrox()
    duplicateVariant(state, 'blue')
    const [original, copy] = state.variants.blue
    const [first, second] = fightsOf(state)
    expect(fightKeyFor(state, 'blue', original)).toBe(first.key)
    expect(fightKeyFor(state, 'blue', copy)).toBe(second.key)
    expect(fightKeyFor(state, 'red', state.variants.red[0])).toBe(second.key)
  })

  it('runs a variant on its own patch and gives the last one left its patch for the page', () => {
    const state = annieVsAatrox()
    duplicateVariant(state, 'blue')
    const copy = activeVariant(state, 'blue')
    setVariantPatch(state, copy, '16.24.1')
    expect(fightsOf(state).map(f => f.patch)).toEqual(['16.23.1', '16.24.1'])
    setVariantPatch(state, copy, '16.23.1')
    expect(copy.patch).toBeNull()

    setVariantPatch(state, copy, '16.24.1')
    removeVariant(state, 'blue', state.variants.blue[0].id)
    expect(state.patch).toBe('16.24.1')
    expect(state.variants.blue[0].patch).toBeNull()
    expect(state.active.blue).toBe(copy.id)
  })

  it('keeps the last variant and shows it after removing the shown one', () => {
    const state = annieVsAatrox()
    duplicateVariant(state, 'blue')
    const [first, second] = state.variants.blue
    removeVariant(state, 'blue', second.id)
    expect(state.active.blue).toBe(first.id)
    removeVariant(state, 'blue', first.id)
    expect(state.variants.blue).toEqual([first])
  })

  it('numbers the variants only while comparing and names their own patch', () => {
    const state = annieVsAatrox()
    expect(variantLabels(state, 'blue', championName)).toEqual(['Annie'])
    duplicateVariant(state, 'blue')
    setVariantPatch(state, activeVariant(state, 'blue'), '16.24.1')
    expect(variantLabels(state, 'blue', championName)).toEqual(['Annie 1', 'Annie 2 · 16.24.1'])
    expect(variantLabels(state, 'red', championName)).toEqual(['Aatrox'])
  })
})
