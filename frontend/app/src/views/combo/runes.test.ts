import { describe, expect, it } from 'vitest'
import type { RuneEntry } from './catalog'
import { SHARD_TREE_ID, fromLegacyRunes, toLegacyRunes } from './runes'

const PRECISION = 8000
const SORCERY = 8200
const image = { full: 'x.png', group: 'rune' }
const rune = (rune_id: number, tree_id: number, row: number): RuneEntry =>
  ({ _id: `r-${rune_id}-${row}`, rune_id, tree_id, row, name: String(rune_id), image })

const runes = [
  rune(8005, PRECISION, 0), rune(8009, PRECISION, 1),
  rune(8226, SORCERY, 1), rune(8236, SORCERY, 2),
  rune(5008, SHARD_TREE_ID, 0), rune(5008, SHARD_TREE_ID, 1)
]
const trees = { primary: PRECISION, secondary: SORCERY }

describe('legacy runes', () => {
  it('sorts the flat list into trees and rows, a shard by its row', () => {
    const refs = [{ runeId: 8005, row: 0 }, { runeId: 8236, row: 2 }, { runeId: 5008, row: 1 }]
    const legacy = toLegacyRunes(refs, trees, runes)
    expect(legacy.primary.runes.map(r => r?.rune_id ?? null)).toEqual([8005, null, null, null])
    expect(legacy.secondary.runes.map(r => r?.rune_id ?? null)).toEqual([null, null, 8236, null])
    expect(legacy.shards.map(r => r?.row ?? null)).toEqual([null, 1, null])
  })

  it('drops runes the patch lacks or that belong to no chosen tree', () => {
    const refs = [{ runeId: 9999, row: 0 }, { runeId: 8226, row: 1 }]
    const legacy = toLegacyRunes(refs, { primary: PRECISION, secondary: null }, runes)
    expect(fromLegacyRunes(legacy).refs).toEqual([])
  })

  it('round-trips the picks and the trees', () => {
    const refs = [{ runeId: 8005, row: 0 }, { runeId: 8009, row: 1 }, { runeId: 8226, row: 1 }, { runeId: 5008, row: 0 }]
    expect(fromLegacyRunes(toLegacyRunes(refs, trees, runes))).toEqual({ refs, trees })
  })
})
