import { describe, expect, it } from 'vitest'
import type { ItemEntry, ItemRequirements } from './catalog'
import { type Wearer, inShop, levelCap, pickBlocker, questReward, shownSlots, slotForPick, slotProblems, slotsForQuest } from './equipment'

const item = (item_id: string, name: string, class_: string, extra: Partial<ItemEntry> = {},
  requirements: Partial<ItemRequirements> = {}): ItemEntry => ({
  _id: `_${item_id}`, item_id, name, class_, gold: 0, from_: [], into: [], shop_classes: [], role: null, pet: null, active: false, stats: {}, limit_groups: {},
  requirements: { champion: null, role_quest: null, summoner_spell: null, level: 1, ranged: false, text: '', ...requirements },
  image: { full: '', group: 'item' }, ...extra
})

const sheen = item('3057', 'Sheen', 'epic item', { limit_groups: { '{a8cc7371}': 1 } })
const trinity = item('3078', 'Trinity Force', 'legendary item', { limit_groups: { '{a8cc7371}': 1, Trinity: 1 } })
const greaves = item('3006', "Berserker's Greaves", 'boots item', { limit_groups: { Boots: 1 } })
const swifties = item('3009', 'Boots of Swiftness', 'boots item', { limit_groups: { Boots: 1 } })
const longSword = item('1036', 'Long Sword', 'Basic')
const tier3 = item('3172', 'Gunmetal Greaves', 'boots item', { limit_groups: { Boots: 1 } }, { role_quest: 'mid' })
const pet = item('1101', 'Scorchclaw Pup', 'starter item', {}, { summoner_spell: 'SummonerSmite' })
const elixir = item('2138', 'Elixir of Iron', 'consumable item', {}, { level: 9 })
const runaans = item('3085', "Runaan's Hurricane", 'legendary item', {}, { ranged: true })
const fireAtWill = item('3901', 'Fire at Will', 'None', {}, { champion: 'Gangplank' })
const midReward = item('1206', 'Noxian Boots', 'role quest item', { role: 'mid' })
const botReward = item('1207', 'Seventh Slot', 'role quest item', { role: 'bot' })
const jungleReward = item('1211', 'Jungle Quest Reward', 'role quest item', { role: 'jungle', pet: '1101' })
const topReward = item('1220', 'Unleashed Teleport', 'role quest item', { role: 'top' })

const wearer = (extra: Partial<Wearer> = {}): Wearer => ({
  champion: { champion_id: 'Gangplank', range_type: 'Melee' }, level: 11, role: null, roleQuest: null,
  summonerspells: ['SummonerFlash', null], ...extra
})
const slots = (...items: (ItemEntry | null)[]) => [...items, ...Array(7 - items.length).fill(null)]

describe('pickBlocker', () => {
  it('names the items of a full group, but not the item it replaces', () => {
    expect(pickBlocker(trinity, 1, slots(sheen), wearer())).toBe('Only 1 of Sheen, Trinity Force per build')
    expect(pickBlocker(trinity, 0, slots(sheen), wearer())).toBeNull()
    expect(pickBlocker(swifties, 0, slots(greaves), wearer())).toBeNull()
    expect(pickBlocker(longSword, 1, slots(longSword), wearer())).toBeNull()
  })

  it('checks the requirements against the champion, quest, summoner spells and level', () => {
    expect(pickBlocker(tier3, 0, slots(), wearer())).toBe("Gunmetal Greaves needs the mid lane quest's reward")
    expect(pickBlocker(tier3, 0, slots(), wearer({ roleQuest: midReward }))).toBeNull()
    expect(pickBlocker(pet, 0, slots(), wearer())).toBe('Scorchclaw Pup needs the summoner spell Smite')
    expect(pickBlocker(pet, 0, slots(), wearer({ summonerspells: [null, 'SummonerSmite'] }))).toBeNull()
    expect(pickBlocker(pet, 0, slots(), wearer({ summonerspells: ['SummonerSmite'], roleQuest: jungleReward })))
      .toBe("The jungle quest's reward replaced Scorchclaw Pup")
    expect(pickBlocker(elixir, 0, slots(), wearer({ level: 8 }))).toBe('Elixir of Iron needs level 9')
    expect(pickBlocker(runaans, 0, slots(), wearer())).toBe("Runaan's Hurricane is only for ranged champions")
    expect(pickBlocker(fireAtWill, 0, slots(), wearer({ champion: { champion_id: 'gangplank', range_type: 'Melee' } }))).toBeNull()
  })

  it('keeps only the group limits for the target dummy', () => {
    const dummy = wearer({ champion: null, level: 1 })
    expect(pickBlocker(elixir, 0, slots(), dummy)).toBeNull()
    expect(pickBlocker(trinity, 1, slots(sheen), dummy)).toBe('Only 1 of Sheen, Trinity Force per build')
  })

  it('takes only boots in the 7th slot, and only with the bot lane reward', () => {
    expect(pickBlocker(greaves, 6, slots(), wearer())).toBe("The 7th item slot needs the bot lane quest's reward")
    expect(pickBlocker(longSword, 6, slots(), wearer({ roleQuest: botReward })))
      .toBe("Long Sword isn't boots; the 7th item slot takes only boots")
    expect(pickBlocker(greaves, 6, slots(), wearer({ roleQuest: botReward }))).toBeNull()
  })
})

describe('slotProblems', () => {
  it('marks every member of a full group and items that lost their requirement', () => {
    const build = slots(sheen, trinity, tier3)
    expect(slotProblems(build, wearer())).toEqual([
      'Only 1 of Sheen, Trinity Force per build', 'Only 1 of Sheen, Trinity Force per build',
      "Gunmetal Greaves needs the mid lane quest's reward", null, null, null, null
    ])
  })
})

describe('the shop and the role quest', () => {
  it('shows champion-bound items only to their champion', () => {
    expect(inShop(fireAtWill, wearer())).toBe(true)
    expect(inShop(fireAtWill, wearer({ champion: { champion_id: 'Annie', range_type: 'Ranged' } }))).toBe(false)
    expect(inShop(fireAtWill, wearer({ champion: null }))).toBe(false)
    expect(inShop(longSword, wearer({ champion: null }))).toBe(true)
  })

  it('shows the jungle pets only to a jungler', () => {
    expect(inShop(pet, wearer())).toBe(false)
    expect(inShop(pet, wearer({ role: 'jungle' }))).toBe(true)
  })

  it('raises the level cap with the top lane reward and shows the 7th slot with the bot lane reward', () => {
    expect(levelCap(topReward)).toBe(20)
    expect(levelCap(midReward)).toBe(18)
    expect(shownSlots(Array(7).fill(null), botReward)).toBe(7)
    expect(shownSlots(Array(7).fill(null), null)).toBe(6)
    expect(shownSlots([null, null, null, null, null, null, '3006'], null)).toBe(7)  // boots left without the reward
  })

  it('takes the first reward of a role by id', () => {
    const items = [botReward, longSword, item('1221', 'Teleport', 'role quest item', { role: 'top' }), topReward]
    expect(questReward(items, 'top')?.item_id).toBe('1220')
    expect(questReward(items, 'bot')?.item_id).toBe('1207')
    expect(questReward(items, 'jungle')).toBeNull()
    expect(questReward(items, null)).toBeNull()
  })

  it('moves the boots into the 7th slot and back like the game', () => {
    const items = [greaves, longSword]
    const withBoots = ['1036', '3006', null, null, null, null, null]
    const moved = slotsForQuest(withBoots, items, 'bot')
    expect(moved).toEqual(['1036', null, null, null, null, null, '3006'])
    expect(slotsForQuest(moved, items, 'mid')).toEqual(['1036', '3006', null, null, null, null, null])
    const full = ['1036', '1036', '1036', '1036', '1036', '1036', '3006']
    expect(slotsForQuest(full, items, null)).toEqual(full)  // no free slot: they stay, marked
    expect(slotsForQuest(['1101', '1036', null, null, null, null, null], [pet, longSword], 'jungle'))
      .toEqual([null, '1036', null, null, null, null, null])  // the pet grew into the upgraded Smite
  })

  it('puts boots bought with the bot lane reward into the empty 7th slot', () => {
    expect(slotForPick(greaves, 2, slots(), botReward)).toBe(6)
    expect(slotForPick(greaves, 2, slots(), null)).toBe(2)
    expect(slotForPick(longSword, 2, slots(), botReward)).toBe(2)
    expect(slotForPick(greaves, 2, [null, null, null, null, null, null, '3009'], botReward)).toBe(2)
  })
})
