import type { Side, SimulationResponse, StatSnapshot } from './api'

// The stat timeline: a champion's state at any tick, and the health line the chart draws for the victim.

/** The state at `tick`: the last snapshot at or before it. */
export function snapshotAt(response: SimulationResponse, side: Side, tick: number): StatSnapshot | null {
  let found: StatSnapshot | null = null
  for (const snapshot of response.stats) {
    if (snapshot.actor !== side) continue
    if (found && snapshot.tick > tick) break
    found = snapshot
  }
  return found
}

export interface HealthLine {
  ticks: number[]
  health: number[]  // damage taken so far + current health: what the stacked damage has to reach for a kill
  shield: number[]  // health + shield on top, like the game's health bar
}

/** Stacked on the damage taken, the gap between the chart's top and this line is the health left. */
export function healthLine(response: SimulationResponse, victim: Side): HealthLine | null {
  const snapshots = response.stats.filter(s => s.actor === victim)
  if (!snapshots.length) return null
  const damageAt = new Map<number, number>()
  for (const { tick, result } of response.effect_list) {
    for (const r of result) {
      if (r.type_ === 'Damage' && r.target === victim) damageAt.set(tick, (damageAt.get(tick) ?? 0) + r.value)
    }
  }
  const ticks = [...new Set([...snapshots.map(s => s.tick), ...damageAt.keys()])].sort((a, b) => a - b)
  const line: HealthLine = { ticks, health: [], shield: [] }
  let damage = 0
  let index = 0
  for (const tick of ticks) {
    damage += damageAt.get(tick) ?? 0
    while (index + 1 < snapshots.length && snapshots[index + 1].tick <= tick) index++
    const { current_hp, shield } = snapshots[index]
    line.health.push(damage + current_hp)
    line.shield.push(damage + current_hp + shield)
  }
  return line
}

export interface StatEntry {
  label: string
  value: string
}

const whole = (value: number) => Math.round(value).toLocaleString('en-US')
const percent = (fraction: number) => `${Math.round(fraction * 100)}%`

/** The compact stat line: health and resource first, penetration and heal power only when there is any. */
export function statEntries(snapshot: StatSnapshot): StatEntry[] {
  const { stats } = snapshot
  const entries: StatEntry[] = [{ label: 'HP', value: `${whole(snapshot.current_hp)} / ${whole(stats.hp)}` }]
  if (snapshot.shield > 0) entries.push({ label: 'Shield', value: whole(snapshot.shield) })
  if (stats.resource === 'mana' || stats.resource === 'energy') {
    const label = stats.resource === 'mana' ? 'Mana' : 'Energy'
    entries.push({ label, value: `${whole(snapshot.current_resource)} / ${whole(stats.resource_max)}` })
  }
  entries.push(
    { label: 'AD', value: whole(stats.ad) },
    { label: 'AP', value: whole(stats.ap) },
    { label: 'Armor', value: whole(stats.armor) },
    { label: 'MR', value: whole(stats.mr) },
    { label: 'AS', value: stats.attack_speed.toFixed(2) },
    { label: 'AH', value: whole(stats.ability_haste) },
    { label: 'Crit', value: percent(stats.crit_chance) },
    { label: 'MS', value: whole(stats.move_speed) }
  )
  const optional: [string, number, (value: number) => string][] = [
    ['Lethality', stats.lethality, whole],
    ['Armor pen', stats.armor_pen_percent, percent],
    ['Magic pen', stats.magic_pen, whole],
    ['Magic pen', stats.magic_pen_percent, percent],
    ['Heal & shield power', stats.heal_and_shield_power, percent]
  ]
  for (const [label, value, format] of optional) {
    if (value > 0) entries.push({ label, value: format(value) })
  }
  return entries
}
