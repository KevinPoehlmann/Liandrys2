import type { RuneEntry, RuneTreeEntry } from './catalog'
import type { RuneRef, RuneTrees } from './variant'

// A rune page in the state is a flat list of picks plus the chosen trees (a tree can be chosen before any of its
// runes). The list's order is the pick order, which tells which secondary rune is the oldest.

export const SHARD_TREE_ID = 0  // the backend's: stat shards have no Data Dragon tree
export const KEYSTONE_ROW = 0
const SECONDARY_PICKS = 2

export type TreeRole = keyof RuneTrees

export interface RuneSelection {
  refs: RuneRef[]
  trees: RuneTrees
}

export interface Tree extends RuneTreeEntry {
  id: number
}

export interface RunePage {
  primary: (RuneEntry | null)[]  // by row, the keystone first
  secondary: RuneEntry[]  // up to two, by row
  shards: (RuneEntry | null)[]  // by row
}

const matches = (rune: RuneEntry, ref: RuneRef) => rune.rune_id === ref.runeId && rune.row === ref.row
const entryOf = (ref: RuneRef, runes: RuneEntry[]) => runes.find(rune => matches(rune, ref)) ?? null

export const isPicked = (refs: RuneRef[], rune: RuneEntry) => refs.some(ref => matches(rune, ref))

/** The trees in id order (Precision, Domination, Sorcery, Inspiration, Resolve). */
export const sortedTrees = (trees: Record<string, RuneTreeEntry>): Tree[] =>
  Object.entries(trees).map(([id, tree]) => ({ ...tree, id: Number(id) })).sort((a, b) => a.id - b.id)

/** A tree's runes by row, each row in the game's order. */
export function treeRows(runes: RuneEntry[], treeId: number): RuneEntry[][] {
  const rows: RuneEntry[][] = []
  for (const rune of runes.filter(r => r.tree_id === treeId)) (rows[rune.row] ??= []).push(rune)
  return Array.from(rows, row => (row ?? []).sort((a, b) => a.slot - b.slot))
}

export function runePage({ refs, trees }: RuneSelection, runes: RuneEntry[]): RunePage {
  const page: RunePage = { primary: Array(4).fill(null), secondary: [], shards: Array(3).fill(null) }
  for (const rune of refs.map(ref => entryOf(ref, runes))) {
    if (!rune) continue
    if (rune.tree_id === SHARD_TREE_ID) page.shards[rune.row] = rune
    else if (rune.tree_id === trees.primary) page.primary[rune.row] = rune
    else if (rune.tree_id === trees.secondary) page.secondary.push(rune)
  }
  page.secondary.sort((a, b) => a.row - b.row)
  return page
}

// Picks the patch lacks are dropped along the way.
const withoutTree = (refs: RuneRef[], treeId: number | null, runes: RuneEntry[]) =>
  refs.filter(ref => { const tree = entryOf(ref, runes)?.tree_id; return tree !== undefined && tree !== treeId })

/** A tree change clears that tree's runes; making the secondary tree the primary one clears the secondary. */
export function pickTree({ refs, trees }: RuneSelection, role: TreeRole, treeId: number, runes: RuneEntry[]): RuneSelection {
  if (trees[role] === treeId) return { refs, trees }
  if (role === 'secondary') {
    if (treeId === trees.primary) return { refs, trees }
    return { refs: withoutTree(refs, trees.secondary, runes), trees: { ...trees, secondary: treeId } }
  }
  let kept = withoutTree(refs, trees.primary, runes)
  const secondary = treeId === trees.secondary ? null : trees.secondary
  if (secondary === null) kept = withoutTree(kept, trees.secondary, runes)
  return { refs: kept, trees: { primary: treeId, secondary } }
}

/** A pick replaces the one in its row. The secondary tree holds two runes of different rows, so a third row
 *  replaces the older pick, like in the client. */
export function pickRune({ refs, trees }: RuneSelection, rune: RuneEntry, runes: RuneEntry[]): RuneSelection {
  const isSecondary = rune.tree_id === trees.secondary
  const allowed = rune.tree_id === SHARD_TREE_ID || rune.tree_id === trees.primary || (isSecondary && rune.row !== KEYSTONE_ROW)
  if (!allowed || isPicked(refs, rune)) return { refs, trees }
  const sameRow = (ref: RuneRef) => { const other = entryOf(ref, runes); return other?.tree_id === rune.tree_id && other.row === rune.row }
  let kept = refs.filter(ref => !sameRow(ref))
  if (isSecondary) {
    const secondary = kept.filter(ref => entryOf(ref, runes)?.tree_id === rune.tree_id)
    if (secondary.length >= SECONDARY_PICKS) kept = kept.filter(ref => ref !== secondary[0])
  }
  return { refs: [...kept, { runeId: rune.rune_id, row: rune.row }], trees }
}
