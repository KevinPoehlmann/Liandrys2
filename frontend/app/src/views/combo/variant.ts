import type { ActionType, RequestAction, Setup, Side, SimulationRequest } from './api'
import { ITEM_SLOTS } from './equipment'
import { SIDES } from './api'
import type { Position } from './championFilter'

// The UI state. Builds name champions, items, runes and summoner spells by their keys, which stay the same across
// patches; the per-patch `_id` is looked up only when the request is built, so one variant can switch its patch.

export interface RuneRef {
  runeId: number
  row: number  // a stat shard is one rune in several rows
}

export interface RuneTrees {
  primary: number | null
  secondary: number | null
}

// The Practice Tool's target dummy, raised in the tool's steps: +100 health, +10 armor and magic resist.
export interface DummySettings {
  bonusHealth: number
  bonusResistances: number
}

export interface Build {
  championId: string | null
  dummy: DummySettings | null  // instead of a champion
  level: number
  abilityPoints: { q: number; w: number; e: number; r: number }
  items: (string | null)[]  // item ids, the position is the slot (i1 .. i7, i7 for the bot lane quest's boots)
  role: Position | null  // only for the pickers: a jungler's quest is done only with Primal Smite
  roleQuest: string | null  // the completed quest's reward item
  summonerspells: (string | null)[]  // keys like "SummonerFlash", the position is the slot (s1, s2)
  runes: RuneRef[]
  runeTrees: RuneTrees  // only for the picker; the request needs just the runes
  scenario: Record<string, number | number[]>
}

export interface ComboAction {
  id: number  // stays while the action moves in its lane, so a selection survives reordering
  slot: ActionType
  delay: number  // seconds, as in the request
  crit: boolean | null
  outcome: string | null
  params: Record<string, number>
}

export interface Variant {
  id: number
  name: string
  patch: string | null
  distance: number
  allowDrafts: boolean
  builds: Record<Side, Build>
  lanes: Record<Side, ComboAction[]>
}

// What a patch's lists give the request: the stable key and the document id.
export interface Catalog {
  champions: { _id: string; champion_id: string }[]
  items: { _id: string; item_id: string }[]
  summonerspells: { _id: string; key: string }[]
  runes: { _id: string; rune_id: number; row: number }[]
}

// Which lane action each entry of the request's combo is; the response's `index` points into it.
export interface ComboRef {
  side: Side
  actionId: number
}

let lastId = 0
export const newId = () => ++lastId

export function emptyBuild(): Build {
  return {
    championId: null,
    dummy: null,
    level: 1,
    abilityPoints: { q: 0, w: 0, e: 0, r: 0 },
    items: Array(ITEM_SLOTS).fill(null),
    role: null,
    roleQuest: null,
    summonerspells: [null, null],
    runes: [],
    runeTrees: { primary: null, secondary: null },
    scenario: {}
  }
}

export function newVariant(name: string, patch: string | null): Variant {
  return {
    id: newId(), name, patch, distance: 100, allowDrafts: false,
    builds: { blue: emptyBuild(), red: emptyBuild() },
    lanes: { blue: [], red: [] }
  }
}

export function newAction(slot: ActionType): ComboAction {
  return { id: newId(), slot, delay: 0, crit: null, outcome: null, params: {} }
}

export const otherSide = (side: Side): Side => (side === 'blue' ? 'red' : 'blue')

function setupOf(build: Build, catalog: Catalog): Setup | null {
  const itemId = (key: string | null) => catalog.items.find(i => i.item_id === key)?._id ?? null
  if (build.dummy) {
    return {
      dummy: { bonus_health: build.dummy.bonusHealth, bonus_resistances: build.dummy.bonusResistances },
      level: 1, ability_points: { q: 0, w: 0, e: 0, r: 0 }, items: build.items.map(itemId), role_quest: null,
      summonerspells: [], runes: [], scenario: { ...build.scenario }
    }
  }
  const champion = catalog.champions.find(c => c.champion_id === build.championId)
  if (!champion) return null
  const spellId = (key: string | null) => catalog.summonerspells.find(s => s.key === key)?._id ?? null
  const runeId = (ref: RuneRef) => catalog.runes.find(r => r.rune_id === ref.runeId && r.row === ref.row)?._id
  return {
    champion_id: champion._id,
    level: build.level,
    ability_points: { ...build.abilityPoints },
    items: build.items.map(itemId),
    role_quest: itemId(build.roleQuest),
    summonerspells: build.summonerspells.map(spellId),
    runes: build.runes.map(runeId).filter((id): id is string => id !== undefined),
    scenario: { ...build.scenario }
  }
}

/** The request for one variant, or null while a side has no champion (or one the patch lacks).
 * The backend runs each actor's actions in their order and both lanes at once, so the lanes are simply concatenated. */
export function toRequest(variant: Variant, catalog: Catalog): { request: SimulationRequest; refs: ComboRef[] } | null {
  const blue = setupOf(variant.builds.blue, catalog)
  const red = setupOf(variant.builds.red, catalog)
  if (!blue || !red) return null
  const combo: RequestAction[] = []
  const refs: ComboRef[] = []
  for (const side of SIDES) {
    for (const action of variant.lanes[side]) {
      combo.push({
        actor: side, target: otherSide(side), action_type: action.slot,
        outcome: action.outcome, crit: action.crit, delay: action.delay, params: { ...action.params }
      })
      refs.push({ side, actionId: action.id })
    }
  }
  const request = { blue, red, allow_drafts: variant.allowDrafts, distance: variant.distance, combo }
  return { request, refs }
}

export function moveAction(lane: ComboAction[], id: number, by: -1 | 1): void {
  const from = lane.findIndex(a => a.id === id)
  const to = from + by
  if (from < 0 || to < 0 || to >= lane.length) return
  const [action] = lane.splice(from, 1)
  lane.splice(to, 0, action)
}

export function removeAction(lane: ComboAction[], id: number): void {
  const index = lane.findIndex(a => a.id === id)
  if (index >= 0) lane.splice(index, 1)
}
