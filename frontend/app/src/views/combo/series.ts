import type { EffectResult, Side, SimulationResponse } from './api'
import { teamOf } from './api'

// The chart's data: one entry per hit, heal or shield, keyed by what the colors split by, then stacked over time.

export type ChartMode = 'dealt' | 'taken' | 'healing'
export type ChartGroup = 'ability' | 'type'

export interface ChartOptions {
  side: Side
  mode: ChartMode
  group: ChartGroup
  mitigated: boolean  // damage taken: also show what resistances and shields took away
}

export interface ChartEntry {
  tick: number
  key: string
  value: number
}

export const MITIGATED = 'Mitigated'

/** "Q", "BA", "Ignite"; a pet's effects carry its name: "tibbers BA". */
export function abilityKey(result: EffectResult): string {
  const name = result.origin?.name ?? result.source.toUpperCase()
  const pet = result.actor.split('.')[1]?.replace(/#\d+$/, '')
  return pet ? `${pet} ${name}` : name
}

export function chartEntries(response: SimulationResponse, options: ChartOptions): ChartEntry[] {
  const { side, mode, group, mitigated } = options
  const entries: ChartEntry[] = []
  for (const { tick, result } of response.effect_list) {
    for (const r of result) {
      if (mode === 'healing') {
        if ((r.type_ === 'Heal' || r.type_ === 'Shield') && teamOf(r.target) === side && r.value > 0) {
          entries.push({ tick, key: r.type_ === 'Shield' ? `${abilityKey(r)} shield` : abilityKey(r), value: r.value })
        }
        continue
      }
      if (r.type_ !== 'Damage') continue
      if (teamOf(mode === 'dealt' ? r.actor : r.target) !== side) continue
      const key = group === 'ability' ? abilityKey(r) : r.damage_sub_type ?? 'True'
      if (r.value > 0) entries.push({ tick, key, value: r.value })
      if (mode === 'taken' && mitigated && r.mitigated > 0) entries.push({ tick, key: MITIGATED, value: r.mitigated })
    }
  }
  return entries
}

export interface Stack {
  keys: string[]  // bottom to top; Mitigated last, on top
  ticks: number[]  // every tick where something changed, from 0
  cumulative: number[][]  // per key: its running total at each tick
  totals: number[]  // per tick: the sum over all keys except Mitigated
}

export function stack(entries: ChartEntry[]): Stack {
  const totalsByKey = new Map<string, number>()
  const byKeyAndTick = new Map<string, number>()
  for (const e of entries) {
    totalsByKey.set(e.key, (totalsByKey.get(e.key) ?? 0) + e.value)
    byKeyAndTick.set(`${e.key}@${e.tick}`, (byKeyAndTick.get(`${e.key}@${e.tick}`) ?? 0) + e.value)
  }
  // Biggest at the bottom, so the shape of the main source isn't shifted by small ones.
  const keys = [...totalsByKey.keys()].sort((a, b) =>
    Number(a === MITIGATED) - Number(b === MITIGATED) || totalsByKey.get(b)! - totalsByKey.get(a)!)
  const ticks = [...new Set([0, ...entries.map(e => e.tick)])].sort((a, b) => a - b)
  const cumulative = keys.map(key => {
    let sum = 0
    return ticks.map(t => (sum += byKeyAndTick.get(`${key}@${t}`) ?? 0))
  })
  const totals = ticks.map((_, i) => keys.reduce((sum, key, k) => (key === MITIGATED ? sum : sum + cumulative[k][i]), 0))
  return { keys, ticks, cumulative, totals }
}

/** The index of the last change at or before `tick`, for the crosshair. */
export function indexAt(stack: Stack, tick: number): number {
  let index = 0
  while (index + 1 < stack.ticks.length && stack.ticks[index + 1] <= tick) index++
  return index
}
