import { describe, expect, it } from 'vitest'
import { buildPath, byId, purchase } from './buildPath'
import type { ItemEntry } from './catalog'

const item = (item_id: string, from_: string[] = [], class_ = 'epic item', role: ItemEntry['role'] = null): ItemEntry => ({
  _id: `_${item_id}`, item_id, name: item_id, class_, gold: 0, from_, into: [], shop_classes: [], role, pet: null, active: false, stats: {},
  limit_groups: {}, requirements: { champion: null, role_quest: null, summoner_spell: null, level: 1, ranged: false, text: '' },
  image: { full: '', group: 'item' }
})

const sword = item('sword')
const phage = item('phage', ['ruby', 'sword'])
const cleaver = item('cleaver', ['phage', 'sword', 'gone'])
const boots = item('boots', [], 'boots item')
const greaves = item('greaves', ['boots'], 'boots item')
const botReward = item('reward', [], 'role quest item', 'bot')
const items = byId([sword, item('ruby'), phage, cleaver, boots, greaves])
const slots = (...ids: (string | null)[]) => [...ids, ...Array(7 - ids.length).fill(null)]

describe('buildPath', () => {
  it('matches each held component once and leaves out unknown items', () => {
    const path = buildPath(cleaver, slots('sword'), items)
    expect(path.parts.map(part => [part.item.item_id, part.slot])).toEqual([['phage', null], ['sword', null]])
    expect(path.parts[0].parts.map(part => [part.item.item_id, part.slot])).toEqual([['ruby', null], ['sword', 0]])
  })

  it('does not use up the parts of a held component', () => {
    const path = buildPath(cleaver, slots('phage', 'sword'), items)
    expect(path.parts.map(part => part.slot)).toEqual([0, 1])
    expect(path.parts[0].parts.map(part => part.slot)).toEqual([null, null])
  })
})

describe('purchase', () => {
  it('fills the first empty slot from the left', () => {
    expect(purchase(sword, slots('ruby', null, 'boots'), items, null)?.slot).toBe(1)
  })

  it('replaces the first component and frees the others', () => {
    expect(purchase(phage, slots('boots', 'sword', 'phage', 'ruby'), items, null))
      .toEqual({ slots: slots('boots', null, 'phage'), slot: 1 })
  })

  it('needs a free slot or a component', () => {
    const full = slots('sword', 'sword', 'sword', 'sword', 'sword', 'sword')
    expect(purchase(boots, full, items, null)).toBeNull()
    expect(purchase(phage, full, items, null)?.slot).toBe(0)
  })

  it('puts boots into the bot lane quest\'s slot and upgrades them there', () => {
    const full = slots('sword', 'sword', 'sword', 'sword', 'sword', 'sword')
    expect(purchase(boots, full, items, botReward)?.slot).toBe(6)
    expect(purchase(greaves, [...full.slice(0, 6), 'boots'], items, botReward)?.slot).toBe(6)
    expect(purchase(sword, full, items, botReward)).toBeNull()
  })
})
