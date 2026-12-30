import { type ActionType, type Actor, type Side, type SimulationResponse, teamOf, toSeconds } from './api'
import {
  type ChartEntry, type ChartGroup, type ChartOptions, MITIGATED, type Stack, actorName, chartEntries, chartVictim, comboSeconds,
  deathsOf
} from './series'
import { snapshotAt } from './stats'
import { TOGETHER, WITHOUT_ITEMS } from './contribution'

// How the chart draws a stack: colors that follow the source, the areas' paths, the value axis and the tiles above.

export const OTHER = 'Other'

// A source keeps its color whatever else is in the combo: the slots are fixed, only items, runes, summoner spells
// and pets share the last two, and anything beyond them folds into "Other" (a generated ninth hue isn't readable).
const FIXED_SLOTS: Record<ChartGroup, Record<string, number>> = {
  ability: { BA: 1, passive: 2, Q: 3, W: 4, E: 5, R: 6 },  // in stacking order: only neighboring slots are validated
  type: { Magic: 1, Physical: 2 },
  item: {}
}
const SHARED_SLOTS = [7, 8]
const NEUTRAL: Record<string, string> = { True: 'var(--series-true)', [MITIGATED]: 'url(#mitigated)', [OTHER]: 'var(--series-other)' }

/** The color of a key of the champion's kit, also when it isn't in the chart. */
export const kitColor = (key: string) => `var(--series-${FIXED_SLOTS.ability[key]})`

export interface Colored {
  entries: ChartEntry[]
  colors: Record<string, string>
}

export function colorEntries(entries: ChartEntry[], group: ChartGroup): Colored {
  const fixed = FIXED_SLOTS[group]
  const totals = new Map<string, number>()
  for (const e of entries) {
    if (!(e.key in fixed) && !(e.key in NEUTRAL)) totals.set(e.key, (totals.get(e.key) ?? 0) + e.value)
  }
  const kept = [...totals.keys()].sort((a, b) => totals.get(b)! - totals.get(a)!).slice(0, SHARED_SLOTS.length)
  const firstSeen = [...new Set(entries.map(e => e.key))].filter(key => kept.includes(key))
  const colors: Record<string, string> = {}
  const folded = entries.map(e => {
    const key = e.key in fixed || e.key in NEUTRAL || kept.includes(e.key) ? e.key : OTHER
    const slot = fixed[key] ?? SHARED_SLOTS[firstSeen.indexOf(key)]
    colors[key] = slot ? `var(--series-${slot})` : NEUTRAL[key] ?? 'var(--series-other)'
    return key === e.key ? e : { ...e, key }
  })
  return { entries: folded, colors }
}

export const TOTAL = 'Total'

/** One color for everything but what was mitigated: by item, when there is no split to show. */
export function totalOnly(entries: ChartEntry[]): Colored {
  return {
    entries: entries.map(e => (e.key === MITIGATED ? e : { ...e, key: TOTAL })),
    colors: { [TOTAL]: 'var(--series-true)', [MITIGATED]: NEUTRAL[MITIGATED] }
  }
}

/** By item: the champion's own part neutral, each item the color of its slot, so it keeps it whatever the values. */
export function itemColors(slots: Record<string, ActionType>): Record<string, string> {
  const items = Object.entries(slots).map(([key, slot]) => [key, `var(--series-${slot.slice(1)})`])
  return { [WITHOUT_ITEMS]: 'var(--series-true)', [TOGETHER]: 'var(--series-other)', ...Object.fromEntries(items) }
}

type Scale = (value: number) => number

const stepEdges = (ticks: number[], endTick: number) => [...ticks, Math.max(endTick, ticks[ticks.length - 1])]

const steps = (edges: number[], values: number[], x: Scale, y: Scale) =>
  values.map((v, i) => `H${x(edges[i + 1])}V${y(values[i + 1] ?? v)}`).join('')

/** A step line through `values` at `ticks`; the last step runs to `endTick`. */
export function stepLine(ticks: number[], values: number[], endTick: number, x: Scale, y: Scale): string {
  const edges = stepEdges(ticks, endTick)
  return `M${x(edges[0])},${y(values[0])}${steps(edges, values, x, y)}`
}

/** A closed step area between `lower` and `upper`; the last step runs to `endTick`. */
export function stepBand(ticks: number[], lower: number[], upper: number[], endTick: number, x: Scale, y: Scale): string {
  const edges = stepEdges(ticks, endTick)
  const back = lower.map((v, i) => `H${x(edges[i])}V${y(lower[i - 1] ?? v)}`).reverse().join('')
  return `M${x(edges[0])},${y(upper[0])}${steps(edges, upper, x, y)}V${y(lower[lower.length - 1])}${back}Z`
}

/** Per key, a closed step area from its base to its top; the last step runs to `endTick`. */
export function areaPaths(stack: Stack, endTick: number, x: Scale, y: Scale): string[] {
  let base = stack.ticks.map(() => 0)
  return stack.cumulative.map(values => {
    const top = values.map((v, i) => v + base[i])
    const path = stepBand(stack.ticks, base, top, endTick, x, y)
    base = top
    return path
  })
}

/** Four gridlines at round values, the top one at or above `max`. */
export function valueTicks(max: number, count = 4): number[] {
  const rough = Math.max(max, 1) / count
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 2.5, 5, 10].map(f => f * power).find(s => s >= rough)!
  return Array.from({ length: count + 1 }, (_, i) => i * step)
}

export interface Tile {
  value: string
  label: string
}

const round = (value: number) => Math.round(value).toLocaleString('en-US')
const time = (ticks: number) => `${toSeconds(ticks)} s`

// Pets have no stat timeline (yet), so their health left stays open.
function healthLeft(response: SimulationResponse, victim: Actor): string {
  const end = snapshotAt(response, victim, Infinity)
  return end ? `${round(end.current_hp)} / ${round(end.stats.hp)}` : '—'
}

export function tiles(response: SimulationResponse, options: ChartOptions, names: Record<Side, string>): Tile[] {
  const all = chartEntries(response, { ...options, mitigated: true })
  const sum = (filter: (e: ChartEntry) => boolean) => all.filter(filter).reduce((s, e) => s + e.value, 0)
  const counted = all.filter(e => e.key !== MITIGATED)
  const total = sum(e => e.key !== MITIGATED)
  const lastHit = counted.length ? Math.max(...counted.map(e => e.tick)) : 0

  if (options.mode === 'healing') {
    const shielding = sum(e => e.key.endsWith(' shield'))
    return [{ value: round(total - shielding), label: 'healing' }, { value: round(shielding), label: 'shielding' }]
  }
  const victim = chartVictim(options)!
  const victimName = actorName(victim, names)
  const [death] = deathsOf(response, victim)
  const deathTile = { value: death === undefined ? healthLeft(response, victim) : time(death),
    label: `${victimName} ${death === undefined ? 'survives' : 'dies'}` }
  const seconds = comboSeconds(response, teamOf(options.actor))
  if (options.mode === 'dealt') {
    return [
      { value: round(total), label: `damage to ${victimName}` },
      { value: seconds ? round(total / seconds) : '—', label: 'DPS of the combo' },
      { value: time(lastHit), label: 'until the last hit' },
      deathTile
    ]
  }
  return [
    { value: round(total), label: 'damage taken' },
    { value: round(sum(e => e.key === MITIGATED)), label: 'mitigated by resistances and shields' },
    { value: time(lastHit), label: 'until the last hit' },
    deathTile
  ]
}
