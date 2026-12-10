// The backend's rule (simulation/ability_points.py): one ability point per level, every rank needs a champion level
// (`rank_levels`), and ranks a script grants (`free_rank_levels`: Yuumi's W, Aphelios' R) cost no point.

export type Slot = 'q' | 'w' | 'e' | 'r'
export type Points = Record<Slot, number>

export interface RankRules {
  maxrank: number
  rank_levels: number[]
  free_rank_levels?: number[]
}

export type ChampionRanks = Record<Slot, RankRules>

export const SLOTS: Slot[] = ['q', 'w', 'e', 'r']

export function freeRanks(rules: RankRules, level: number): number {
  return (rules.free_rank_levels ?? []).filter((free) => free <= level).length
}

function boughtRankLevels(rules: RankRules, rank: number, level: number): number[] | null {
  const free = freeRanks(rules, level)
  if (rank > rules.maxrank || rank < free || rules.rank_levels.length < rank) return null
  return rules.rank_levels.slice(free, rank)
}

export function learnable(champion: ChampionRanks, points: Points, level: number): boolean {
  const bought: number[] = []
  for (const slot of SLOTS) {
    const levels = boughtRankLevels(champion[slot], points[slot], level)
    if (levels === null) return false
    bought.push(...levels)
  }
  // The rank needing the highest level is bought at `level`, the next one a level before, and so on.
  return bought.sort((a, b) => b - a).every((needed, index) => needed <= level - index)
}

export function canChange(champion: ChampionRanks, points: Points, slot: Slot, by: 1 | -1, level: number): boolean {
  return learnable(champion, { ...points, [slot]: points[slot] + by }, level)
}

/** The points after a level or champion change: free ranks added, then the ranks needing the highest level dropped
 * until the rest is learnable. */
export function fitToLevel(champion: ChampionRanks, points: Points, level: number): Points {
  const fitted = { ...points }
  for (const slot of SLOTS) {
    fitted[slot] = Math.min(Math.max(fitted[slot], freeRanks(champion[slot], level)), champion[slot].maxrank)
  }
  while (!learnable(champion, fitted, level)) {
    const slot = latestBoughtRank(champion, fitted, level)
    if (slot === null) break
    fitted[slot]--
  }
  return fitted
}

function latestBoughtRank(champion: ChampionRanks, points: Points, level: number): Slot | null {
  let latest: Slot | null = null
  let latestLevel = -Infinity
  for (const slot of SLOTS) {
    const rules = champion[slot]
    if (points[slot] <= freeRanks(rules, level)) continue
    const needed = rules.rank_levels[points[slot] - 1] ?? Infinity
    if (needed >= latestLevel) {
      latest = slot
      latestLevel = needed
    }
  }
  return latest
}

/** A usual skill order for a new champion or level: R whenever possible, every basic ability once, then Q, W, E maxed. */
export function defaultPoints(champion: ChampionRanks, level: number): Points {
  const points: Points = { q: 0, w: 0, e: 0, r: 0 }
  for (let current = 1; current <= level; current++) {
    for (const slot of SLOTS) points[slot] = Math.max(points[slot], freeRanks(champion[slot], current))
    const unlearned = SLOTS.filter(slot => slot !== 'r' && points[slot] === 0)
    const order: Slot[] = ['r', ...unlearned, 'q', 'w', 'e']
    const slot = order.find(s => learnable(champion, { ...points, [s]: points[s] + 1 }, current))
    if (slot) points[slot]++
  }
  return fitToLevel(champion, points, level)
}
