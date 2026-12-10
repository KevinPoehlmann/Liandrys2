import type { RuneEntry } from './catalog'
import type { RuneRef, RuneTrees } from './variant'

// The state keeps runes as a flat list of keys plus the chosen trees; the legacy rune picker wants them by tree and row.
// Goes with the legacy picker once the setup panel has its own.

export const SHARD_TREE_ID = 0  // the backend's: stat shards have no Data Dragon tree

export interface LegacyRunes {
  primary: { treeId: number | null; runes: (RuneEntry | null)[] }
  secondary: { treeId: number | null; runes: (RuneEntry | null)[] }
  shards: (RuneEntry | null)[]
}

export function toLegacyRunes(refs: RuneRef[], trees: RuneTrees, runes: RuneEntry[]): LegacyRunes {
  const legacy: LegacyRunes = {
    primary: { treeId: trees.primary, runes: Array(4).fill(null) },
    secondary: { treeId: trees.secondary, runes: Array(4).fill(null) },
    shards: Array(3).fill(null)
  }
  for (const ref of refs) {
    const rune = runes.find(r => r.rune_id === ref.runeId && r.row === ref.row)
    if (!rune) continue
    if (rune.tree_id === SHARD_TREE_ID) legacy.shards[rune.row] = rune
    else if (rune.tree_id === trees.primary) legacy.primary.runes[rune.row] = rune
    else if (rune.tree_id === trees.secondary) legacy.secondary.runes[rune.row] = rune
  }
  return legacy
}

export function fromLegacyRunes(legacy: LegacyRunes): { refs: RuneRef[]; trees: RuneTrees } {
  const picked = [...legacy.primary.runes, ...legacy.secondary.runes, ...legacy.shards]
    .filter((rune): rune is RuneEntry => rune !== null)
  return {
    refs: picked.map(rune => ({ runeId: rune.rune_id, row: rune.row })),
    trees: { primary: legacy.primary.treeId, secondary: legacy.secondary.treeId }
  }
}
