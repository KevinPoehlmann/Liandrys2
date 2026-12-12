import { describe, expect, it } from 'vitest'
import { pickSpell } from './summoners'

describe('pickSpell', () => {
  it('fills a slot', () => {
    expect(pickSpell([null, null], 1, 'SummonerDot')).toEqual([null, 'SummonerDot'])
  })

  it('swaps a spell from the other slot instead of taking it twice', () => {
    expect(pickSpell(['SummonerFlash', 'SummonerDot'], 1, 'SummonerFlash')).toEqual(['SummonerDot', 'SummonerFlash'])
    expect(pickSpell(['SummonerFlash', null], 1, 'SummonerFlash')).toEqual([null, 'SummonerFlash'])
  })
})
