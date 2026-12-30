import type { Actor, EffectResult, Origin, OriginKind, Side, SimulationResponse } from './api'
import { SIDES, TICK_SECONDS, teamOf } from './api'
import { otherSide } from './variant'

// The chart's data: one entry per hit, heal or shield, keyed by what the colors split by, then stacked over time.

export type ChartMode = 'dealt' | 'taken' | 'healing'
export type ChartGroup = 'ability' | 'type' | 'item'  // by item: contribution.ts splits the total

export interface ChartOptions {
  actor: Actor  // a champion ('blue') or a pet without its instance number ('blue.ghoul' for all of Yorick's ghouls)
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

/** 'blue.ghoul#2' → 'blue.ghoul': the chart shows all instances of a pet as one actor. */
export const petGroup = (actor: Actor): Actor => actor.replace(/#\d+$/, '')

const isPet = (actor: Actor) => actor.includes('.')

/** "Annie" for a champion, "Tibbers" for a pet. */
export function actorName(actor: Actor, names: Record<Side, string>): string {
  const pet = petGroup(actor).split('.')[1]
  return pet ? pet[0].toUpperCase() + pet.slice(1) : names[teamOf(actor)]
}

/** The chart's actors in the response: each champion, followed by its pets in the order they first acted or were hit. */
export function chartActors(response: SimulationResponse): Actor[] {
  const pets = new Set<Actor>()
  for (const { result } of response.effect_list) {
    for (const r of result) [r.actor, r.target].filter(isPet).forEach(a => pets.add(petGroup(a)))
  }
  return SIDES.flatMap(side => [side, ...[...pets].filter(pet => teamOf(pet) === side)])
}

/** Whose damage the chart is about is the victim: the other champion when dealing, the actor itself otherwise. */
export function chartVictim(options: ChartOptions): Actor | null {
  if (options.mode === 'healing') return null
  return options.mode === 'dealt' ? otherSide(teamOf(options.actor)) : options.actor
}

/** The ticks the victim (or, for a pet group, each of its instances) died at. */
export function deathsOf(response: SimulationResponse, victim: Actor): number[] {
  return Object.entries(response.deaths).filter(([actor]) => petGroup(actor) === victim).map(([, tick]) => tick).sort((a, b) => a - b)
}

/** "Q", "BA", "Ignite"; a pet's effects carry its name: "tibbers BA". */
export function abilityKey(result: EffectResult): string {
  const name = result.origin?.name ?? result.source.toUpperCase()
  const pet = petGroup(result.actor).split('.')[1]
  return pet ? `${pet} ${name}` : name
}

// A champion's damage dealt includes its pets' (Annie's combo with Tibbers), but only what hit the other champion, so the
// stack compares with that champion's health line; damage to a pet shows as the pet's damage taken.
function dealtBy(r: EffectResult, actor: Actor): boolean {
  const dealer = isPet(actor) ? petGroup(r.actor) === actor : teamOf(r.actor) === actor
  return dealer && r.target === otherSide(teamOf(actor))
}

/** Where a key of the coloring by ability comes from, for its icon: "tibbers BA" is an attack of blue's pet. */
export interface KeySource {
  side: Side
  origin: Origin
  pet: string | null
  shield: boolean
}

export type KeySources = Record<string, Partial<Record<Side, KeySource>>>

export function keySources(response: Pick<SimulationResponse, 'effect_list'>): KeySources {
  const sources: KeySources = {}
  for (const r of response.effect_list.flatMap(e => e.result)) {
    if (!r.origin) continue
    const side = teamOf(r.actor)
    const shield = r.type_ === 'Shield'
    const pet = isPet(r.actor) ? actorName(r.actor, { blue: '', red: '' }) : null
    const key = shield ? `${abilityKey(r)} shield` : abilityKey(r)
    sources[key] ??= {}
    sources[key][side] ??= { side, origin: r.origin, pet, shield }
  }
  return sources
}

// The keys of a champion's own kit, in the order the chart shows them.
export const KIT = ['BA', 'passive', 'Q', 'W', 'E', 'R']
const AFTER_KIT: OriginKind[] = ['summoner', 'item', 'rune', 'vamp']

/** The fixed place of a key in the coloring by ability: the kit, the pets' attacks and abilities, then the rest by kind. */
export function keyRank(key: string, sources: KeySources): number {
  const source = sources[key]?.blue ?? sources[key]?.red
  const inKit = KIT.indexOf(source?.origin.name ?? key)
  if (inKit >= 0) return source?.pet ? KIT.length + inKit : inKit
  const kind = source ? AFTER_KIT.indexOf(source.origin.kind) : -1
  return 2 * KIT.length + (kind >= 0 ? kind : AFTER_KIT.length)
}

export function chartEntries(response: Pick<SimulationResponse, 'effect_list'>, options: ChartOptions): ChartEntry[] {
  const { actor, mode, group, mitigated } = options
  const received = (r: EffectResult) => petGroup(r.target) === actor
  const entries: ChartEntry[] = []
  for (const { tick, result } of response.effect_list) {
    for (const r of result) {
      if (mode === 'healing') {
        if ((r.type_ === 'Heal' || r.type_ === 'Shield') && received(r) && r.value > 0) {
          entries.push({ tick, key: r.type_ === 'Shield' ? `${abilityKey(r)} shield` : abilityKey(r), value: r.value })
        }
        continue
      }
      if (r.type_ !== 'Damage') continue
      if (!(mode === 'dealt' ? dealtBy(r, actor) : received(r))) continue
      const key = group === 'type' ? r.damage_sub_type ?? 'True' : abilityKey(r)
      if (r.value > 0) entries.push({ tick, key, value: r.value })
      if (mode === 'taken' && mitigated && r.mitigated > 0) entries.push({ tick, key: MITIGATED, value: r.mitigated })
    }
  }
  return entries
}

/** When the side's last action ends (cast time or windup, channel, dash), in seconds: what the DPS divides by, so damage
 * landing after the combo (a burn, a slow projectile) counts without stretching the time. Null without that time. */
export function comboSeconds(response: Pick<SimulationResponse, 'actions'>, side: Side): number | null {
  const ends = response.actions.filter(a => teamOf(a.actor) === side).map(a => Math.max(a.end, a.channel_end ?? 0, a.dash_end ?? 0))
  const end = Math.max(0, ...ends)
  return end > 0 ? end * TICK_SECONDS : null
}

export interface Stack {
  keys: string[]  // bottom to top; Mitigated last, on top
  ticks: number[]  // every tick where something changed, from 0
  cumulative: number[][]  // per key: its running total at each tick
  totals: number[]  // per tick: the sum over all keys except Mitigated
}

/** Bottom to top by `rank`; without one, or within the same rank, the biggest at the bottom, so small ones don't shift it. */
export function stack(entries: ChartEntry[], rank: (key: string) => number = () => 0): Stack {
  const totalsByKey = new Map<string, number>()
  const byKeyAndTick = new Map<string, number>()
  for (const e of entries) {
    totalsByKey.set(e.key, (totalsByKey.get(e.key) ?? 0) + e.value)
    byKeyAndTick.set(`${e.key}@${e.tick}`, (byKeyAndTick.get(`${e.key}@${e.tick}`) ?? 0) + e.value)
  }
  const keys = [...totalsByKey.keys()].sort((a, b) =>
    Number(a === MITIGATED) - Number(b === MITIGATED) || rank(a) - rank(b) || totalsByKey.get(b)! - totalsByKey.get(a)!)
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
