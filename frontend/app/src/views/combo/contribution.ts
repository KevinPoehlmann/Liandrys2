import type { ActionType, ContributionResponse, SimulationResponse } from './api'
import { teamOf } from './api'
import { type ChartOptions, MITIGATED, type Stack, chartEntries, comboSeconds } from './series'
import { snapshotAt } from './stats'

// Leave-one-out: an item's value is what the combo loses without it. Damage and healing count per second of the combo
// (until the side's last action ends), so attack speed, haste, mana and tenacity are worth the time they save. Damage
// taken counts the health and shields left at the end, so health items are worth something too.

export const WITHOUT_ITEMS = 'No items'
// What the items give only together, when none gives anything alone.
export const TOGETHER = 'Items together'

type Run = Pick<SimulationResponse, 'effect_list' | 'actions'>

export interface Line {
  ticks: number[]  // every tick where the total changed, from 0
  totals: number[]
}

export interface ItemValue {
  slot: ActionType
  itemId: string
  value: number | null  // per second; damage taken: health. Null: the run failed, the combo takes no time, a pet's health
  perThousandGold: number | null  // null: no price (rewards) or no value
  error: string | null
}

/** The chart's running total at each tick where it changed, without what was mitigated. */
export function totalLine(response: Pick<SimulationResponse, 'effect_list'>, options: ChartOptions): Line {
  const byTick = new Map<number, number>()
  for (const e of chartEntries(response, options)) {
    if (e.key !== MITIGATED) byTick.set(e.tick, (byTick.get(e.tick) ?? 0) + e.value)
  }
  const ticks = [...new Set([0, ...byTick.keys()])].sort((a, b) => a - b)
  let sum = 0
  return { ticks, totals: ticks.map(t => (sum += byTick.get(t) ?? 0)) }
}

export function valueAt(line: Line, tick: number): number {
  let index = 0
  while (index + 1 < line.ticks.length && line.ticks[index + 1] <= tick) index++
  return line.totals[index]
}

const finalTotal = (line: Line) => line.totals[line.totals.length - 1]

/** The whole fight's total per second of the combo (DPS when dealing damage). */
export function comboRate(run: Run, options: ChartOptions): number | null {
  const seconds = comboSeconds(run, teamOf(options.actor))
  return seconds === null ? null : finalTotal(totalLine(run, options)) / seconds
}

function healthLeft(whole: SimulationResponse, actor: string): number | null {
  const end = snapshotAt(whole, actor, Infinity)
  return end ? end.current_hp + end.shield : null
}

function valueOf(whole: SimulationResponse, run: ContributionResponse['items'][number], options: ChartOptions): number | null {
  if (options.mode === 'taken') {
    const health = healthLeft(whole, options.actor)
    const without = run.health_left[options.actor]
    return health === null || without === undefined ? null : health - without
  }
  const rate = comboRate(whole, options)
  const without = comboRate(run, options)
  return rate === null || without === null ? null : rate - without
}

/** Best first; the raw leave-one-out values, which don't add up when items strengthen each other. */
export function itemValues(whole: SimulationResponse, contribution: ContributionResponse, options: ChartOptions,
                           goldOf: (itemId: string) => number): ItemValue[] {
  const values = contribution.items.map(run => {
    const base = { slot: run.slot, itemId: run.item_id }
    if (run.error) return { ...base, value: null, perThousandGold: null, error: run.error.detail }
    const value = valueOf(whole, run, options)
    const gold = goldOf(run.item_id)
    return { ...base, value, perThousandGold: value !== null && gold > 0 ? (value / gold) * 1000 : null, error: null }
  })
  return values.sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity))
}

export interface ItemStack {
  stack: Stack
  slots: Record<string, ActionType>  // the item keys' slots, for their colors and their "without" line
  rates: Record<string, number>  // per key its part of the combo's rate (DPS); together the whole build's
}

const clamp = (value: number, max: number) => Math.min(Math.max(value, 0), max)

/**
 * The chart's total split into the champion without items and each item. What all items add together (whole build
 * minus no items) is split in proportion to the items' DPS alone, so the parts add up; without synergy that is exact,
 * with it an approximation of Shapley values. Null when the run without items failed or the combo takes no time.
 */
export function itemStack(whole: SimulationResponse, contribution: ContributionResponse, options: ChartOptions,
                          nameOf: (slot: ActionType, itemId: string) => string): ItemStack | null {
  const bareRun = contribution.without_items
  const fullRate = comboRate(whole, options)
  const bareRate = bareRun && !bareRun.error ? comboRate(bareRun, options) : null
  if (!bareRun || fullRate === null || bareRate === null) return null
  const runs = contribution.items.filter(run => !run.error)
  const gains = runs.map(run => Math.max(fullRate - (comboRate(run, options) ?? fullRate), 0))
  const sum = gains.reduce((a, b) => a + b, 0)
  const weights = gains.map(gain => (sum > 0 ? gain / sum : 0))
  const itemsRate = clamp(fullRate - bareRate, fullRate)

  const full = totalLine(whole, options)
  const bare = totalLine(bareRun, options)
  const ticks = [...new Set([...full.ticks, ...bare.ticks])].sort((a, b) => a - b)
  const itemsAt = ticks.map(tick => clamp(valueAt(full, tick) - valueAt(bare, tick), valueAt(full, tick)))

  const slots: Record<string, ActionType> = {}
  const itemKeys = runs.map(run => {
    const name = nameOf(run.slot, run.item_id)
    const key = name in slots ? `${name} (${run.slot})` : name  // two of the same item
    slots[key] = run.slot
    return key
  })
  const order = itemKeys.map((_, i) => i).sort((a, b) => weights[b] - weights[a])
  const keys = [WITHOUT_ITEMS, ...order.map(i => itemKeys[i])]
  const cumulative = [ticks.map((t, i) => valueAt(full, t) - itemsAt[i]), ...order.map(i => itemsAt.map(items => items * weights[i]))]
  const rates: Record<string, number> = { [WITHOUT_ITEMS]: fullRate - itemsRate }
  order.forEach(i => { rates[itemKeys[i]] = itemsRate * weights[i] })
  if (sum === 0 && itemsAt.some(items => items > 0)) {
    keys.push(TOGETHER)
    cumulative.push(itemsAt)
    rates[TOGETHER] = itemsRate
  }
  return { stack: { keys, ticks, cumulative, totals: ticks.map(t => valueAt(full, t)) }, slots, rates }
}
