import type { ActionTiming, ActionType, BuffInterval, Side, SimulationResponse, StatusInterval, StatusType } from './api'
import { teamOf, toSeconds, toTicks } from './api'
import type { SlotInfo } from './catalog'
import type { ComboAction, ComboRef } from './variant'

// What the timeline draws, from the last response. All times are ticks; the timeline shows the simulated time,
// so a block sits where the action really ran, not where its delay asked for.

export interface Block {
  actionId: number | null  // null: the backend ran it without a combo entry
  slot: ActionType
  stage: number  // above 0: a recast
  cast: number
  row: number  // above 0: it ran during another action (Lux E's detonation during R), so it goes below that one
  start: number
  castEnd: number  // the end of the cast time or windup
  end: number  // the lane moves on here: after a channel or dash
  interrupted: boolean
  cooldownReady: number | null
  anchor: number | null  // where the action's delay counts from; only on the first run of a combo entry
}

export type GapKind = 'delay' | 'cooldown' | 'cc' | 'waiting'

export interface Gap {
  actionId: number | null
  kind: GapKind
  row: number  // its action's
  from: number
  to: number
}

export interface LaneLayout {
  blocks: Block[]
  gaps: Gap[]
  statuses: StatusInterval[]
  buffs: BuffInterval[]
  hits: number[]  // ticks where the side or its pets dealt damage
}

// Statuses that stop some action. Which one stops which slot is the backend's rule (`Character.check_action_delay`);
// the timeline only needs to tell CC apart from a cooldown or other waiting.
const CONTROL: StatusType[] = [
  'Airborne', 'Berserk', 'Charm', 'Disarm', 'Flee', 'Ground', 'Polymorph', 'Root', 'Silence', 'Sleep',
  'Stasis', 'Stun', 'Suppression', 'Suspension', 'Taunt'
]

export const isControl = (status: StatusType) => CONTROL.includes(status)

const laneEnd = (timing: ActionTiming) => Math.max(timing.end, timing.channel_end ?? 0, timing.dash_end ?? 0)

export function layoutLane(response: SimulationResponse, refs: ComboRef[], lane: ComboAction[], side: Side): LaneLayout {
  const statuses = mergeStatuses(response.statuses.filter(s => s.bearer === side))
  const blocks: Block[] = []
  const gaps: Gap[] = []
  const seen = new Set<number>()
  const timings = response.actions.filter(a => a.actor === side)
  const rows = new Map(packRows(timings.map(t => ({ cast: t.cast, start: t.start, end: laneEnd(t) })))
    .map(({ bar, row }) => [bar.cast, row]))
  for (const timing of timings) {
    const row = rows.get(timing.cast)!
    const ref = timing.index === null ? undefined : refs[timing.index]
    const action = lane.find(a => a.id === ref?.actionId)
    const firstRun = timing.index !== null && !seen.has(timing.index)
    if (timing.index !== null) seen.add(timing.index)
    // The backend added the delay to the lane's end, so subtracting it gives that end back exactly.
    const anchor = firstRun && action ? timing.earliest - toTicks(action.delay) : null
    const previousCast = [...blocks].reverse().find(b => b.slot === timing.action_type)
    const block: Block = {
      actionId: action?.id ?? null, slot: timing.action_type, stage: timing.stage, cast: timing.cast, row,
      start: timing.start, castEnd: timing.end,
      end: laneEnd(timing),
      interrupted: timing.interrupted, cooldownReady: timing.cooldown_ready, anchor
    }
    if (anchor !== null && anchor < timing.earliest) {
      gaps.push({ actionId: block.actionId, kind: 'delay', row, from: anchor, to: timing.earliest })
    }
    gaps.push(...waits(block.actionId, row, timing.earliest, timing.start, previousCast?.cooldownReady ?? null, statuses))
    blocks.push(block)
  }
  const hits = response.effect_list
    .filter(e => e.result.some(r => r.type_ === 'Damage' && r.value > 0 && teamOf(r.actor) === side))
    .map(e => e.tick)
  return { blocks, gaps, statuses, buffs: response.buffs.filter(b => b.bearer === side), hits }
}

/** One interval per status and ability while it lasts: a zone that keeps refreshing its slow (Lux E) is one slow.
 * The strength is the first one's. */
export function mergeStatuses(statuses: StatusInterval[]): StatusInterval[] {
  const merged: StatusInterval[] = []
  const latest = new Map<string, StatusInterval>()
  for (const status of [...statuses].sort((a, b) => a.start - b.start)) {
    const key = [status.type_, status.source, status.origin?.kind, status.origin?.name].join('|')
    const previous = latest.get(key)
    if (previous && (previous.end === null || status.start <= previous.end)) {
      previous.end = previous.end === null || status.end === null ? null : Math.max(previous.end, status.end)
    } else {
      const interval = { ...status }
      latest.set(key, interval)
      merged.push(interval)
    }
  }
  return merged
}

/** Why an action started after `earliest`: first its own cooldown, then CC, else something the timeline doesn't show
 * (resource, a buff that blocks the slot, a stage condition). */
function waits(actionId: number | null, row: number, earliest: number, start: number, cooldownReady: number | null,
               statuses: StatusInterval[]): Gap[] {
  const gaps: Gap[] = []
  let from = earliest
  if (cooldownReady !== null && cooldownReady > from && from < start) {
    const to = Math.min(cooldownReady, start)
    gaps.push({ actionId, kind: 'cooldown', row, from, to })
    from = to
  }
  if (from < start) {
    const controlled = statuses.some(s => isControl(s.type_) && s.start < start && (s.end ?? Infinity) > from)
    gaps.push({ actionId, kind: controlled ? 'cc' : 'waiting', row, from, to: start })
  }
  return gaps
}

/** The delay that makes an action start at `tick` (dragging, "start at an event"), in whole ticks and never negative. */
export function delayFor(block: Block, tick: number): number | null {
  if (block.anchor === null) return null
  return toSeconds(Math.max(0, Math.round(tick - block.anchor)))
}

export interface LaneEvent {
  tick: number
  label: string
}

/** Moments of a lane another lane can snap to or start at: casts, their ends, hits it lands, CC it takes. */
export function laneEvents(layout: LaneLayout, response: SimulationResponse, side: Side,
                           nameOf: (slot: ActionType) => string = slot => slot.toUpperCase()): LaneEvent[] {
  const events: LaneEvent[] = []
  for (const block of layout.blocks) {
    const name = block.stage > 0 ? `${nameOf(block.slot)} (recast ${block.stage + 1})` : nameOf(block.slot)
    events.push({ tick: block.start, label: `${name} starts` })
    if (block.castEnd > block.start) events.push({ tick: block.castEnd, label: `${name} cast time ends` })
    if (block.end > block.castEnd) events.push({ tick: block.end, label: `${name} ends` })
  }
  for (const event of response.effect_list) {
    const hits = event.result.filter(r => r.type_ === 'Damage' && teamOf(r.actor) === side)
    for (const name of new Set(hits.map(h => h.origin?.name ?? h.source.toUpperCase()))) {
      events.push({ tick: event.tick, label: `${name} hits` })
    }
  }
  for (const status of layout.statuses.filter(s => isControl(s.type_))) {
    events.push({ tick: status.start, label: `${status.type_} starts` })
    if (status.end !== null) events.push({ tick: status.end, label: `${status.type_} ends` })
  }
  return events.sort((a, b) => a.tick - b.tick)
}

/** Rows for bars that may overlap (blocks, buffs, cooldowns): each bar takes the first row that is free at its start.
 * `end` null runs to the fight's end. */
export function packRows<T extends { start: number; end: number | null }>(bars: T[]): { bar: T; row: number }[] {
  const rowEnds: number[] = []
  return [...bars].sort((a, b) => a.start - b.start).map(bar => {
    let row = rowEnds.findIndex(end => end <= bar.start)
    if (row < 0) row = rowEnds.length
    rowEnds[row] = bar.end ?? Infinity
    return { bar, row }
  })
}

// One lane of the timeline: a side's variant, laid out from the fight it runs in.
export interface TimelineLane {
  key: string
  side: Side
  name: string
  icon: string | null
  actions: ComboAction[]
  layout: LaneLayout | null
  info: (slot: ActionType) => SlotInfo
  snapTicks: number[]  // the events of the other lane in the same fight
  failed: number | null  // the action its fight failed at
  stale: boolean  // laid out from an older combo (the newest one failed or is still running)
}
