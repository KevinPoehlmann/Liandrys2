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

// One side's build and lane. The variants of one side are compared, each against the other side's only variant.
export interface SideVariant {
  id: number
  patch: string | null  // null: the page's patch; a compared variant can have its own (comparing patches)
  build: Build
  lane: ComboAction[]
}

export interface ComboState {
  patch: string | null
  distance: number
  allowDrafts: boolean
  variants: Record<Side, SideVariant[]>
  active: Record<Side, number>  // the variant shown in the timeline and the setup, by id
}

// One simulation: one variant per side. It holds the state's own objects, so editing a fight's build edits the state.
export interface Fight {
  key: string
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

const newSideVariant = (): SideVariant => ({ id: newId(), patch: null, build: emptyBuild(), lane: [] })

export function newState(patch: string | null): ComboState {
  const variants = { blue: [newSideVariant()], red: [newSideVariant()] }
  return { patch, distance: 100, allowDrafts: false, variants, active: { blue: variants.blue[0].id, red: variants.red[0].id } }
}

/** The side with several variants; only one side compares at a time. */
export const comparedSide = (state: ComboState): Side | null => SIDES.find(side => state.variants[side].length > 1) ?? null

export const activeVariant = (state: ComboState, side: Side): SideVariant =>
  state.variants[side].find(v => v.id === state.active[side]) ?? state.variants[side][0]

const fightKey = (pair: Record<Side, SideVariant>) => `${pair.blue.id}-${pair.red.id}`

/** One fight per variant of the compared side against the other side's variant, or the one fight. */
export function fightsOf(state: ComboState): Fight[] {
  const compared = comparedSide(state)
  const pairs: Record<Side, SideVariant>[] = compared
    ? state.variants[compared].map(v => ({ [compared]: v, [otherSide(compared)]: state.variants[otherSide(compared)][0] }) as Record<Side, SideVariant>)
    : [{ blue: state.variants.blue[0], red: state.variants.red[0] }]
  return pairs.map(pair => ({
    key: fightKey(pair),
    patch: (compared ? pair[compared].patch : null) ?? state.patch,
    distance: state.distance,
    allowDrafts: state.allowDrafts,
    builds: { blue: pair.blue.build, red: pair.red.build },
    lanes: { blue: pair.blue.lane, red: pair.red.lane }
  }))
}

export const activeFightKey = (state: ComboState) =>
  fightKey({ blue: activeVariant(state, 'blue'), red: activeVariant(state, 'red') })

/** The fight a side's variant runs in: against the other side's shown variant. */
export const fightKeyFor = (state: ComboState, side: Side, variant: SideVariant) =>
  fightKey({ [side]: variant, [otherSide(side)]: activeVariant(state, otherSide(side)) } as Record<Side, SideVariant>)

// Two for now (owner). Only one side compares, since two would make 2 × 2 fights.
export const MAX_VARIANTS = 2

export const canDuplicate = (state: ComboState, side: Side) =>
  state.variants[side].length < MAX_VARIANTS && state.variants[otherSide(side)].length === 1

/** Adds a copy of the side's shown variant and shows it. */
export function duplicateVariant(state: ComboState, side: Side): boolean {
  if (!canDuplicate(state, side)) return false
  const copy: SideVariant = JSON.parse(JSON.stringify(activeVariant(state, side)))
  copy.id = newId()
  copy.lane.forEach(action => { action.id = newId() })
  state.variants[side].push(copy)
  state.active[side] = copy.id
  return true
}

/** The last variant left takes its own patch to the page, so its fight stays the same. */
export function removeVariant(state: ComboState, side: Side, id: number): void {
  const variants = state.variants[side]
  const index = variants.findIndex(v => v.id === id)
  if (variants.length < 2 || index < 0) return
  variants.splice(index, 1)
  if (state.active[side] === id) state.active[side] = variants[Math.min(index, variants.length - 1)].id
  if (variants.length === 1) {
    state.patch = variants[0].patch ?? state.patch
    variants[0].patch = null
  }
}

/** The page's patch counts as none of its own, so the variant follows a later change of the page's patch. */
export function setVariantPatch(state: ComboState, variant: SideVariant, patch: string): void {
  variant.patch = patch === state.patch ? null : patch
}

/** "Aatrox 1", "Aatrox 2 · 16.24.1": numbered while the side compares, with the patch where it's the variant's own. */
export function variantLabels(state: ComboState, side: Side, nameOf: (build: Build) => string, withPatch = true): string[] {
  const variants = state.variants[side]
  return variants.map((v, i) => {
    const name = variants.length > 1 ? `${nameOf(v.build)} ${i + 1}` : nameOf(v.build)
    return v.patch && withPatch ? `${name} · ${v.patch}` : name
  })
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

/** The request for one fight, or null while a side has no champion (or one the patch lacks).
 * The backend runs each actor's actions in their order and both lanes at once, so the lanes are simply concatenated. */
/** Both sides' setups for the setup panel and the tooltips. A target dummy with the side's items stands in for a champion
 *  that isn't picked yet, so the other side needn't wait for it. */
export function toSetupRequest(fight: Fight, catalog: Catalog) {
  const orDummy = (build: Build) => setupOf(build, catalog)
    ?? setupOf({ ...build, championId: null, dummy: { bonusHealth: 0, bonusResistances: 0 }, scenario: {} }, catalog)
  return { blue: orDummy(fight.builds.blue), red: orDummy(fight.builds.red), allow_drafts: fight.allowDrafts }
}

export function toRequest(fight: Fight, catalog: Catalog): { request: SimulationRequest; refs: ComboRef[] } | null {
  const blue = setupOf(fight.builds.blue, catalog)
  const red = setupOf(fight.builds.red, catalog)
  if (!blue || !red) return null
  const combo: RequestAction[] = []
  const refs: ComboRef[] = []
  for (const side of SIDES) {
    for (const action of fight.lanes[side]) {
      combo.push({
        actor: side, target: otherSide(side), action_type: action.slot,
        outcome: action.outcome, crit: action.crit, delay: action.delay, params: { ...action.params }
      })
      refs.push({ side, actionId: action.id })
    }
  }
  const request = { blue, red, allow_drafts: fight.allowDrafts, distance: fight.distance, combo }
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
