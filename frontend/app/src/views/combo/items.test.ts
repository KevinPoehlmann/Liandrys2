import { describe, expect, it } from 'vitest'
import type { ItemEntry } from './catalog'
import { availableFilters, bestMatch, itemGroups, itemsOfClass, nextEmptySlot, statLines, totalGold } from './items'

const item = (item_id: string, name: string, class_: string, gold: number, stats: Record<string, number> = {}, active = false): ItemEntry =>
  ({ _id: `_${item_id}`, item_id, name, class_, gold, from_: [], into: [], shop_classes: [], stats, active, role: null, pet: null, limit_groups: {}, image: { full: '', group: 'item' },
    requirements: { champion: null, role_quest: null, summoner_spell: null, level: 1, ranged: false, text: '' } })

const items = [
  item('3031', 'Infinity Edge', 'legendary item', 3450, { ad: 65, 'critical strike chance percent': 0.25 }),
  item('3157', "Zhonya's Hourglass", 'legendary item', 3250, { ap: 105, armor: 50 }, true),
  item('3142', "Youmuu's Ghostblade", 'legendary item', 2800, { ad: 55, lethality: 18 }, true),
  item('1036', 'Long Sword', 'Basic', 350, { ad: 10 }),
  item('3067', 'Kindlegem', 'epic item', 800, { hp: 200 }),
  item('3006', "Berserker's Greaves", 'boots item', 1100, { attackspeed: 0.25, movementspeed: 45 }),
  item('1509', 'Gusto', 'tower and minion item', 0, { ad: 100 }),
  item('3901', '<rarityLegendary>Fire at Will</rarityLegendary>', 'None', 0)
]
const names = (query: string, filters: string[] = []) =>
  itemGroups(items, query, filters).map(group => `${group.label}: ${group.items.map(i => i.name).join(', ')}`)

describe('itemGroups', () => {
  it('groups in section order, cheapest first, and hides what isn\'t bought', () => {
    expect(names('')).toEqual([
      "Boots: Berserker's Greaves",
      'Basic: Long Sword',
      'Epic: Kindlegem',
      "Legendary: Youmuu's Ghostblade, Zhonya's Hourglass, Infinity Edge"
    ])
  })

  it('needs every chosen filter', () => {
    expect(names('', ['ad'])).toEqual(['Basic: Long Sword', "Legendary: Youmuu's Ghostblade, Infinity Edge"])
    expect(names('', ['ad', 'active'])).toEqual(["Legendary: Youmuu's Ghostblade"])
  })

  it('counts flat and percent variants as one stat', () => {
    expect(names('', ['armorpen'])).toEqual(["Legendary: Youmuu's Ghostblade"])
  })

  it('combines the search with the filters', () => {
    expect(names('edge', ['ad'])).toEqual(['Legendary: Infinity Edge'])
  })
})

describe('itemsOfClass', () => {
  it('takes the class from the components when an item names none', () => {
    const bounty = { ...item('3867', 'Bounty of Worlds', 'legendary item', 400), shop_classes: ['Support' as const] }
    const bloodsong = { ...item('3877', 'Bloodsong', 'legendary item', 400), from_: ['3867', 'gone'] }
    const rod = { ...item('1058', 'Rod', 'Basic', 1200), shop_classes: ['Mage' as const] }
    expect(itemsOfClass([bounty, bloodsong, rod], 'Support')).toEqual([bounty, bloodsong])
    expect(itemsOfClass([bounty, bloodsong, rod], null)).toHaveLength(3)
  })

  it('keeps the boots on every tab', () => {
    const boots = { ...item('3006', 'Greaves', 'boots item', 1100), shop_classes: ['Marksman' as const] }
    expect(itemsOfClass([boots], 'Mage')).toEqual([boots])
  })
})

describe('availableFilters', () => {
  it('offers only filters a pickable item matches', () => {
    const keys = availableFilters(items).map(filter => filter.key)
    expect(keys).toEqual(['ad', 'crit', 'as', 'armorpen', 'ap', 'hp', 'armor', 'ms', 'active'])
  })
})

describe('bestMatch', () => {
  it('prefers a name starting with the query over the section order', () => {
    expect(bestMatch(items, 'long', [])?.name).toBe('Long Sword')
    expect(bestMatch(items, 'in', [])?.name).toBe('Infinity Edge')  // over the epic Kindlegem, which only contains it
    expect(bestMatch(items, 'nothing', [])).toBeNull()
  })
})

describe('nextEmptySlot', () => {
  it('looks after the slot and wraps around', () => {
    expect(nextEmptySlot(['a', null, 'b', null], 1)).toBe(3)
    expect(nextEmptySlot([null, 'a', 'b', 'c'], 2)).toBe(0)
    expect(nextEmptySlot(['a', 'b'], 0)).toBeNull()
  })
})

describe('totalGold', () => {
  it('adds the costs of the filled slots', () => {
    expect(totalGold(['3031', null, '1036'], items)).toBe(3800)
  })
})

describe('statLines', () => {
  it('writes percent stats as percent and flat ones as they are', () => {
    expect(statLines({ ad: 65, 'critical strike chance percent': 0.25, attackspeed: 0.15, hp_regen: 0.8, mana: 0 }))
      .toEqual([
        { icon: 'ad', text: '65 Attack damage' }, { icon: 'crit', text: '25% Critical strike chance' },
        { icon: 'as', text: '15% Attack speed' }, { icon: 'hp', text: '0.8 Health regen per second' }
      ])
  })
})
