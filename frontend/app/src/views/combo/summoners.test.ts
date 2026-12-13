import { describe, expect, it } from 'vitest'
import type { ItemEntry, SummonerEntry } from './catalog'
import { pickSpell, spellOptions, withSmite } from './summoners'

describe('pickSpell', () => {
  it('fills a slot', () => {
    expect(pickSpell([null, null], 1, 'SummonerDot')).toEqual([null, 'SummonerDot'])
  })

  it('swaps a spell from the other slot instead of taking it twice', () => {
    expect(pickSpell(['SummonerFlash', 'SummonerDot'], 1, 'SummonerFlash')).toEqual(['SummonerDot', 'SummonerFlash'])
    expect(pickSpell(['SummonerFlash', null], 1, 'SummonerFlash')).toEqual([null, 'SummonerFlash'])
  })
})

const spell = (key: string): SummonerEntry => ({ _id: `_${key}`, key, name: key.replace('Summoner', ''), image: { full: '', group: 'spell' } })
const item = (item_id: string, name: string, extra: Partial<ItemEntry> = {}): ItemEntry => ({
  _id: `_${item_id}`, item_id, name, class_: 'starter item', gold: 0, role: null, pet: null, active: false, stats: {}, limit_groups: {},
  image: { full: '', group: 'item' },
  requirements: { champion: null, role_quest: null, summoner_spell: null, level: 1, ranged: false, text: '' }, ...extra
})
const spells = [spell('SummonerFlash'), spell('SummonerSmite')]
const items = [
  item('1101', 'Scorchclaw Pup'), item('1103', 'Mosstomper Seedling'),
  item('1209', 'Jungle Quest Reward', { class_: 'role quest item', role: 'jungle', pet: '1103' }),
  item('1211', 'Jungle Quest Reward', { class_: 'role quest item', role: 'jungle', pet: '1101' })
]

describe('a jungler and Smite', () => {
  it('offers Smite once per jungle reward to a jungler, by pet, else once', () => {
    expect(spellOptions(spells, items, true).map(option => `${option.id} ${option.pet?.name ?? ''}`.trim()))
      .toEqual(['SummonerFlash', 'SummonerSmite:1209 Mosstomper Seedling', 'SummonerSmite:1211 Scorchclaw Pup'])
    expect(spellOptions(spells, items, false).map(option => option.id)).toEqual(['SummonerFlash', 'SummonerSmite'])
  })

  it('takes Smite into an empty slot, else the one without Flash', () => {
    expect(withSmite(['SummonerFlash', null])).toEqual(['SummonerFlash', 'SummonerSmite'])
    expect(withSmite(['SummonerFlash', 'SummonerDot'])).toEqual(['SummonerFlash', 'SummonerSmite'])
    expect(withSmite(['SummonerDot', 'SummonerFlash'])).toEqual(['SummonerSmite', 'SummonerFlash'])
    expect(withSmite(['SummonerSmite', 'SummonerDot'])).toEqual(['SummonerSmite', 'SummonerDot'])
  })
})
