import { describe, expect, it } from 'vitest'
import { type ChampionRanks, type Points, canChange, defaultPoints, fitToLevel, learnable } from './abilityPoints'

const basic = { maxrank: 5, rank_levels: [1, 3, 5, 7, 9] }
const ult = { maxrank: 3, rank_levels: [6, 11, 16] }
const vayne: ChampionRanks = { q: basic, w: basic, e: basic, r: ult }
const udyrSlot = { maxrank: 6, rank_levels: [1, 3, 5, 7, 9, 11] }
const udyr: ChampionRanks = { q: udyrSlot, w: udyrSlot, e: udyrSlot, r: udyrSlot }
const yuumi: ChampionRanks = { ...vayne, w: { maxrank: 5, rank_levels: [2, 3, 5, 7, 9], free_rank_levels: [1] } }
const aphelios: ChampionRanks = { ...vayne, r: { ...ult, free_rank_levels: [6, 11, 16] } }

const points = (q: number, w: number, e: number, r: number): Points => ({ q, w, e, r })

describe('learnable', () => {
  it('allows one point per level', () => {
    expect(learnable(vayne, points(1, 1, 1, 0), 3)).toBe(true)
    expect(learnable(vayne, points(2, 1, 1, 0), 3)).toBe(false)
  })

  it('checks the level each rank needs', () => {
    expect(learnable(vayne, points(1, 1, 1, 1), 5)).toBe(false)
    expect(learnable(vayne, points(3, 1, 1, 1), 6)).toBe(true)
  })

  it('lets Udyr spend a point on every level up to 20', () => {
    expect(learnable(udyr, points(6, 6, 6, 2), 20)).toBe(true)
    expect(learnable(udyr, points(6, 6, 6, 1), 18)).toBe(false)
  })

  it('needs the free ranks and charges no point for them', () => {
    expect(learnable(yuumi, points(1, 1, 0, 0), 1)).toBe(true)
    expect(learnable(yuumi, points(1, 0, 0, 0), 1)).toBe(false)
  })
})

describe('canChange', () => {
  it('refuses to remove a free rank', () => {
    expect(canChange(yuumi, points(0, 1, 0, 0), 'w', -1, 1)).toBe(false)
  })
})

describe('fitToLevel', () => {
  it('drops the ranks needing the highest level first', () => {
    expect(fitToLevel(vayne, points(3, 1, 1, 1), 5)).toEqual(points(3, 1, 1, 0))
    expect(fitToLevel(vayne, points(3, 2, 1, 0), 4)).toEqual(points(2, 1, 1, 0))
  })

  it('keeps learnable points', () => {
    expect(fitToLevel(vayne, points(3, 1, 1, 1), 6)).toEqual(points(3, 1, 1, 1))
  })

  it('adds the free ranks of the new level', () => {
    expect(fitToLevel(aphelios, points(2, 2, 1, 0), 6)).toEqual(points(2, 2, 1, 1))
    expect(fitToLevel(yuumi, points(0, 0, 0, 0), 1)).toEqual(points(0, 1, 0, 0))
  })

  it('caps the ranks of a new champion with fewer ranks', () => {
    expect(fitToLevel(vayne, points(6, 6, 6, 2), 20)).toEqual(points(5, 5, 5, 2))
  })
})

describe('defaultPoints', () => {
  it('takes R when possible, each basic ability once, then maxes Q', () => {
    expect(defaultPoints(vayne, 1)).toEqual(points(1, 0, 0, 0))
    expect(defaultPoints(vayne, 3)).toEqual(points(1, 1, 1, 0))
    expect(defaultPoints(vayne, 6)).toEqual(points(3, 1, 1, 1))
    expect(defaultPoints(vayne, 18)).toEqual(points(5, 5, 5, 3))
  })

  it('leaves the free ranks free', () => {
    expect(defaultPoints(aphelios, 6)).toEqual(points(3, 2, 1, 1))
    expect(defaultPoints(yuumi, 2)).toEqual(points(1, 1, 1, 0))
  })
})
