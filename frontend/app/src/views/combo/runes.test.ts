import { describe, expect, it } from 'vitest'
import type { RuneEntry } from './catalog'
import { type RuneSelection, SHARD_TREE_ID, pickRune, pickTree, runePage, sortedTrees, treeRows } from './runes'

const PRECISION = 8000
const DOMINATION = 8100
const SORCERY = 8200
const image = { full: 'x.png', group: 'rune' }
const rune = (rune_id: number, tree_id: number, row: number, slot = 0): RuneEntry =>
  ({ _id: `r-${rune_id}-${row}`, rune_id, tree_id, row, slot, name: String(rune_id), image })

const runes = [
  rune(8010, PRECISION, 0, 1), rune(8005, PRECISION, 0, 0), rune(8009, PRECISION, 1),
  rune(8112, DOMINATION, 0), rune(8126, DOMINATION, 1),
  rune(8229, SORCERY, 0), rune(8226, SORCERY, 1), rune(8210, SORCERY, 2), rune(8234, SORCERY, 2, 1), rune(8236, SORCERY, 3),
  rune(5008, SHARD_TREE_ID, 0), rune(5005, SHARD_TREE_ID, 0, 1), rune(5008, SHARD_TREE_ID, 1)
]
const byId = (runeId: number, row?: number) => runes.find(r => r.rune_id === runeId && (row === undefined || r.row === row))!
const ref = (runeId: number, row: number) => ({ runeId, row })
const page = (refs: RuneSelection['refs']): RuneSelection => ({ refs, trees: { primary: PRECISION, secondary: SORCERY } })
const pickAll = (start: RuneSelection, ...picks: RuneEntry[]) => picks.reduce((selection, r) => pickRune(selection, r, runes), start)

describe('rune lists', () => {
  it('orders the trees by id and a tree\'s rows by slot', () => {
    const trees = { 8200: { name: 'Sorcery', image }, 8000: { name: 'Precision', image } }
    expect(sortedTrees(trees).map(tree => tree.id)).toEqual([PRECISION, SORCERY])
    expect(treeRows(runes, PRECISION).map(row => row.map(r => r.rune_id))).toEqual([[8005, 8010], [8009]])
  })

  it('sorts the picks into the page, a shard by its row, and drops runes of no chosen tree', () => {
    const refs = [ref(8236, 3), ref(8005, 0), ref(8226, 1), ref(5008, 1), ref(8112, 0), ref(9999, 0)]
    const shown = runePage(page(refs), runes)
    expect(shown.primary.map(r => r?.rune_id ?? null)).toEqual([8005, null, null, null])
    expect(shown.secondary.map(r => r.rune_id)).toEqual([8226, 8236])
    expect(shown.shards.map(r => r?.row ?? null)).toEqual([null, 1, null])
  })
})

describe('picking runes', () => {
  it('replaces the pick in the same row', () => {
    const picked = pickAll(page([]), byId(8005), byId(8009), byId(8010), byId(5008, 0), byId(5005))
    expect(picked.refs).toEqual([ref(8009, 1), ref(8010, 0), ref(5005, 0)])
  })

  it('keeps two secondary runes of different rows and drops the older one for a third row', () => {
    const picked = pickAll(page([]), byId(8226), byId(8210), byId(8236))
    expect(picked.refs).toEqual([ref(8210, 2), ref(8236, 3)])
  })

  it('makes a new pick in a secondary row the newest, so the other one goes next', () => {
    const picked = pickAll(page([]), byId(8226), byId(8210), byId(8234), byId(8236))
    expect(picked.refs).toEqual([ref(8234, 2), ref(8236, 3)])
  })

  it('refuses a secondary keystone and runes of trees that aren\'t chosen', () => {
    const start = page([ref(8005, 0)])
    expect(pickAll(start, byId(8229), byId(8112))).toEqual(start)
  })
})

describe('picking trees', () => {
  const full = page([ref(8005, 0), ref(8009, 1), ref(8226, 1), ref(8236, 3), ref(5008, 0)])

  it('clears the runes of the replaced tree', () => {
    expect(pickTree(full, 'primary', DOMINATION, runes))
      .toEqual({ refs: [ref(8226, 1), ref(8236, 3), ref(5008, 0)], trees: { primary: DOMINATION, secondary: SORCERY } })
    expect(pickTree(full, 'secondary', DOMINATION, runes).refs).toEqual([ref(8005, 0), ref(8009, 1), ref(5008, 0)])
  })

  it('clears the secondary tree when it becomes the primary one', () => {
    expect(pickTree(full, 'primary', SORCERY, runes))
      .toEqual({ refs: [ref(5008, 0)], trees: { primary: SORCERY, secondary: null } })
  })

  it('refuses the primary tree as the secondary one and keeps a repeated pick', () => {
    expect(pickTree(full, 'secondary', PRECISION, runes)).toEqual(full)
    expect(pickTree(full, 'primary', PRECISION, runes)).toEqual(full)
  })
})
