import type { ActionType, Side } from './api'

// League's pseudo-random crits (wiki "Critical strike", Algorithm): an attack crits with min(luck × streak, cap).
// `streak` is 1 + the attacks without a crit against the same target, capped at 5; 20 % of the missing chance always
// applies, so cap = 1 − 0.2 × (1 − chance). Riot's luck table isn't public: it is solved here so the long-run crit
// rate equals the crit chance (63 % gives 0.46, the wiki says 0.5), so the odds are a close estimate.

export const MAX_STREAK = 5
const LUCK_STEP = 0.005

const luckCache = new Map<number, number>()

const capFor = (chance: number) => 1 - 0.2 * (1 - chance)
const critOdds = (luck: number, streak: number, chance: number) => Math.min(luck * streak, capFor(chance))

function longRunRate(luck: number, chance: number): number {
  let attacksUntilCrit = 0
  let noCritYet = 1
  for (let streak = 1; noCritYet > 1e-12 && streak < 1000; streak++) {
    attacksUntilCrit += noCritYet
    noCritYet *= 1 - critOdds(luck, Math.min(streak, MAX_STREAK), chance)
  }
  return 1 / attacksUntilCrit
}

/** The luck modifier for a crit chance, defined every 0.5 % (the chance is rounded down, as in League). */
export function luckModifier(chance: number): number {
  const steps = Math.floor(chance / LUCK_STEP + 1e-9)
  if (steps <= 0) return 0
  if (steps * LUCK_STEP >= 1) return 1
  const cached = luckCache.get(steps)
  if (cached !== undefined) return cached
  const stepChance = steps * LUCK_STEP
  let low = 0
  let high = 1
  for (let i = 0; i < 50; i++) {
    const mid = (low + high) / 2
    if (longRunRate(mid, stepChance) < stepChance) low = mid
    else high = mid
  }
  luckCache.set(steps, low)
  return low
}

/** How likely 0…n crits are in a row of attacks against one target, each with its own crit chance, from a fresh streak. */
export function critCountOdds(chances: number[]): number[] {
  // state[streak][crits]: the probability of being there after the attacks so far
  let state = [new Map<number, number>([[0, 1]])]
  for (const rawChance of chances) {
    const chance = Math.min(Math.max(rawChance, 0), 1)
    const luck = luckModifier(chance)
    const next: Map<number, number>[] = []
    const add = (streak: number, crits: number, p: number) => {
      const row = (next[streak - 1] ??= new Map())
      row.set(crits, (row.get(crits) ?? 0) + p)
    }
    state.forEach((row, index) => row?.forEach((p, crits) => {
      const streak = index + 1
      const crit = critOdds(luck, streak, chance)
      if (crit > 0) add(1, crits + 1, p * crit)
      if (crit < 1) add(Math.min(streak + 1, MAX_STREAK), crits, p * (1 - crit))
    }))
    state = next
  }
  const odds = Array<number>(chances.length + 1).fill(0)
  state.forEach(row => row?.forEach((p, crits) => { odds[crits] += p }))
  return odds
}

export type CritNote =
  | { kind: 'odds'; crits: number; attacks: number; probability: number }
  | { kind: 'expected' }

/** What the detail panel says about a lane's attacks: the picked number of crits and how likely it is. */
export function critNote(picks: (boolean | null)[], chances: number[]): CritNote {
  if (picks.some(pick => pick === null)) return { kind: 'expected' }
  const crits = picks.filter(Boolean).length
  return { kind: 'odds', crits, attacks: picks.length, probability: critCountOdds(chances)[crits] }
}

/** Crits by expectation: each attack adds its crit chance, and crits once that adds up to half a crit more than it got.
 * So the number of crits is the expected one, rounded, and they are spread evenly; fixed picks count as they are. */
export function picksByExpectation(chances: number[], fixed: (boolean | null)[]): boolean[] {
  let owed = 0
  return chances.map((chance, i) => {
    owed += chance
    const crit = fixed[i] ?? owed >= 0.5 - 1e-9
    if (crit) owed -= 1
    return crit
  })
}

interface Attack { slot: ActionType; crit: boolean | null }
type Lanes<T extends Attack> = Record<Side, T[]>
type ChanceOf<T extends Attack> = (side: Side, attack: T) => number

const attacksOf = <T extends Attack>(lane: T[]) => lane.filter(action => action.slot === 'ba')

/** Either every attack of the combo is picked or every one uses the expected value. */
export const picksCrits = <T extends Attack>(lanes: Lanes<T>) =>
  Object.values(lanes).some(lane => attacksOf(lane).some(attack => attack.crit !== null))

/** Sets one attack's crit; leaving or entering the expected value takes the whole combo along. */
export function setCrit<T extends Attack>(lanes: Lanes<T>, target: T, value: boolean | null, chanceOf: ChanceOf<T>): void {
  if (value === null) {
    for (const lane of Object.values(lanes)) attacksOf(lane).forEach(attack => { attack.crit = null })
    return
  }
  const wasPicking = picksCrits(lanes)
  target.crit = value
  if (wasPicking) return
  for (const [side, lane] of Object.entries(lanes) as [Side, T[]][]) {
    const attacks = attacksOf(lane)
    const picks = picksByExpectation(attacks.map(attack => chanceOf(side, attack)),
      attacks.map(attack => (attack === target ? value : null)))
    attacks.forEach((attack, i) => { attack.crit = picks[i] })
  }
}

/** A new attack follows the combo: the expected value, or a pick by expectation after the lane's picks. */
export function critForNewAttack<T extends Attack>(lanes: Lanes<T>, side: Side, chanceOf: ChanceOf<T>, chance: number): boolean | null {
  if (!picksCrits(lanes)) return null
  const attacks = attacksOf(lanes[side])
  const chances = [...attacks.map(attack => chanceOf(side, attack)), chance]
  return picksByExpectation(chances, attacks.map(attack => attack.crit)).pop()!
}
