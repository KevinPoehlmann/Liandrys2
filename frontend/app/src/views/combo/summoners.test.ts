import { describe, expect, it } from 'vitest'
import type { ItemEntry, SummonerEntry } from './catalog'
import { jungleBlocker, pickSpell, spellOptions, spellProblem, withSmite, withoutUpgrades } from './summoners'

describe('pickSpell', () => {
  it('fills a slot', () => {
    expect(pickSpell([null, null], 1, 'SummonerDot')).toEqual([null, 'SummonerDot'])
  })

  it('swaps a spell from the other slot instead of taking it twice', () => {
    expect(pickSpell(['SummonerFlash', 'SummonerDot'], 1, 'SummonerFlash')).toEqual(['SummonerDot', 'SummonerFlash'])
    expect(pickSpell(['SummonerFlash', null], 1, 'SummonerFlash')).toEqual([null, 'SummonerFlash'])
  })
})

const spell = (key: string, name: string, extra: Partial<SummonerEntry> = {}): SummonerEntry => ({
  _id: `_${key}`, key, name, upgrade_of: null, pet: null, image: { full: '', group: 'spell' }, ...extra
})
const item = (item_id: string, name: string, extra: Partial<ItemEntry> = {}): ItemEntry => ({
  _id: `_${item_id}`, item_id, name, class_: 'starter item', gold: 0, from_: [], into: [], shop_classes: [], role: null, pet: null, active: false,
  stats: {}, limit_groups: {}, image: { full: '', group: 'item' },
  requirements: { champion: null, role_quest: null, summoner_spell: null, level: 1, ranged: false, text: '' }, ...extra
})
const UNLEASHED = 'S5_SummonerSmitePlayerGanker'
const SCORCHCLAW_SMITE = 'SummonerSmiteAvatarOffensive'
const upgrade = { upgrade_of: 'SummonerSmite' }
const spells = [
  spell('SummonerFlash', 'Flash'), spell('SummonerSmite', 'Smite'), spell(UNLEASHED, 'Unleashed Smite', upgrade),
  spell('SummonerSmiteAvatarDefensive', 'Primal Smite', { ...upgrade, pet: '1103' }),
  spell(SCORCHCLAW_SMITE, 'Primal Smite', { ...upgrade, pet: '1101' })
]
const scorchclaw = item('1101', 'Scorchclaw Pup', { requirements: { ...item('', '').requirements, summoner_spell: 'SummonerSmite' } })
const items = [
  scorchclaw, item('1103', 'Mosstomper Seedling'),
  item('1209', 'Jungle Quest Reward', { class_: 'role quest item', role: 'jungle', pet: '1103' }),
  item('1211', 'Jungle Quest Reward', { class_: 'role quest item', role: 'jungle', pet: '1101' })
]
const optionOf = (key: string) => spellOptions(spells, items, true).find(option => option.spell.key === key)!

describe('a jungler and Smite', () => {
  it("offers Smite's upgrades only to a jungler, the Primal Smites by pet with their reward", () => {
    const options = spellOptions(spells, items, true)
    expect(options.map(option => `${option.spell.name} ${option.pet?.name ?? ''} ${option.reward?.item_id ?? ''}`.trim()))
      .toEqual(['Flash', 'Primal Smite Mosstomper Seedling 1209', 'Primal Smite Scorchclaw Pup 1211', 'Smite', 'Unleashed Smite'])
    expect(spellOptions(spells, items, false).map(option => option.spell.name)).toEqual(['Flash', 'Smite'])
  })

  it('keeps Smite or one of its upgrades in one slot', () => {
    const selected = ['SummonerFlash', 'SummonerSmite']
    expect(jungleBlocker(optionOf('SummonerFlash'), 1, selected, spells, [])).toBe('A jungler needs Smite')
    expect(jungleBlocker(null, 1, selected, spells, [])).toBe('A jungler needs Smite')
    expect(jungleBlocker(optionOf(SCORCHCLAW_SMITE), 1, selected, spells, [])).toBeNull()
    expect(jungleBlocker(optionOf('SummonerSmite'), 0, selected, spells, [])).toBeNull()
  })

  it('gives Unleashed Smite only with a pet in the items', () => {
    expect(jungleBlocker(optionOf(UNLEASHED), 1, [null, 'SummonerSmite'], spells, [scorchclaw])).toBeNull()
    expect(jungleBlocker(optionOf(UNLEASHED), 1, [null, 'SummonerSmite'], spells, [null]))
      .toBe('Unleashed Smite needs a jungle pet in the items')
    expect(spellProblem(spells[2], [null])).toBe('Unleashed Smite needs a jungle pet in the items')
    expect(spellProblem(spells[2], [scorchclaw])).toBeNull()
  })

  it('swaps an upgrade with Smite in the other slot', () => {
    const same = (a: string, b: string) => (a === UNLEASHED ? 'SummonerSmite' : a) === (b === UNLEASHED ? 'SummonerSmite' : b)
    expect(pickSpell(['SummonerFlash', 'SummonerSmite'], 0, UNLEASHED, same)).toEqual([UNLEASHED, 'SummonerFlash'])
  })

  it('takes Smite into an empty slot, else the one without Flash', () => {
    expect(withSmite(['SummonerFlash', null], spells)).toEqual(['SummonerFlash', 'SummonerSmite'])
    expect(withSmite(['SummonerFlash', 'SummonerDot'], spells)).toEqual(['SummonerFlash', 'SummonerSmite'])
    expect(withSmite(['SummonerDot', 'SummonerFlash'], spells)).toEqual(['SummonerSmite', 'SummonerFlash'])
    expect(withSmite(['SummonerSmite', 'SummonerDot'], spells)).toEqual(['SummonerSmite', 'SummonerDot'])
    expect(withSmite([UNLEASHED, 'SummonerDot'], spells)).toEqual([UNLEASHED, 'SummonerDot'])
  })

  it('turns the upgrades back into Smite without the jungle role', () => {
    expect(withoutUpgrades(['SummonerFlash', SCORCHCLAW_SMITE], spells)).toEqual(['SummonerFlash', 'SummonerSmite'])
  })
})
