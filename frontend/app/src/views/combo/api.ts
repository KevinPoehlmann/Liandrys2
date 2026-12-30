// The user API's request and response (backend: models/request.py, models/result.py). Times in the response are ticks.

export type Side = 'blue' | 'red'
export const SIDES: Side[] = ['blue', 'red']

// 'blue', 'red', or a pet below its owner: 'blue.tibbers', 'blue.ghoul#2'
export type Actor = string

export const teamOf = (actor: Actor) => actor.split('.')[0] as Side

export type ActionType =
  | 'ba' | 'q' | 'w' | 'e' | 'r' | 'passive' | 's1' | 's2'
  | 'i1' | 'i2' | 'i3' | 'i4' | 'i5' | 'i6' | 'i7' | 'rq'
  | 'x1' | 'x2' | 'x3' | 'x4' | 'x5' | 'x6' | 'x7' | 'x8' | 'x9'

export type StatusType =
  | 'Airborne' | 'Berserk' | 'Blind' | 'Charm' | 'Cripple' | 'Disarm' | 'Drowsy' | 'Flee' | 'Ground'
  | 'Invulnerable' | 'Kinematics' | 'Nearsight' | 'Polymorph' | 'Replace' | 'Root' | 'Silence' | 'Sleep'
  | 'Slow' | 'Stasis' | 'Stun' | 'Suppression' | 'Untargetable' | 'Grievous Wounds' | 'Suspension' | 'Taunt'

export type EffectType = 'Damage' | 'Heal' | 'Shield' | 'Status' | 'Cost' | 'Regen'
export type DamageSubType = 'Physical' | 'Magic' | 'True' | 'Adaptive'
export type OriginKind = 'ability' | 'passive' | 'attack' | 'summoner' | 'item' | 'rune' | 'regen' | 'vamp'

export const TICK_SECONDS = 0.033

/** Like the backend's `to_ticks`: rounds up to whole ticks after removing float noise. */
export function toTicks(seconds: number): number {
  return Math.ceil(Number((seconds / TICK_SECONDS).toFixed(6)))
}

export function toSeconds(ticks: number): number {
  return Number((ticks * TICK_SECONDS).toFixed(3))
}

export interface RequestAction {
  actor: Actor
  target: Actor
  action_type: ActionType
  outcome: string | null
  crit: boolean | null
  delay: number  // seconds after the end of the actor's previous action
  params: Record<string, number>
}

export interface DummySetup {
  bonus_health: number
  bonus_resistances: number
}

export interface Setup {
  champion_id?: string
  dummy?: DummySetup  // instead of a champion: level 1, no ability points, items only
  level: number
  ability_points: { q: number; w: number; e: number; r: number }
  items: (string | null)[]
  role_quest: string | null
  summonerspells: (string | null)[]
  runes: string[]
  scenario: Record<string, number | number[]>
}

export interface SetupRequest {
  blue: Setup
  red: Setup
  allow_drafts: boolean
}

export interface SimulationRequest extends SetupRequest {
  distance: number
  combo: RequestAction[]
}

export interface Origin {
  kind: OriginKind
  name: string
  buff: string | null
}

export interface EffectResult {
  source: ActionType
  actor: Actor
  target: Actor
  type_: EffectType
  value: number
  raw: number
  mitigated: number
  overheal: number
  damage_sub_type: DamageSubType | null
  origin: Origin | null
  cast: number | null
}

export interface TickEvent {
  tick: number
  result: EffectResult[]
}

export interface ActionTiming {
  index: number | null  // its position in the request's combo
  actor: Actor
  action_type: ActionType
  stage: number  // the index of the ability stage that ran; above 0 it was a recast
  cast: number
  earliest: number
  start: number
  end: number
  channel_end: number | null
  dash_end: number | null
  cooldown_ready: number | null
  interrupted: boolean
}

export interface StatusInterval {
  bearer: Actor
  type_: StatusType
  start: number
  end: number | null
  strength: number
  source: Actor
  origin: Origin | null
}

export interface BuffInterval {
  bearer: Actor
  name: string
  source: Actor
  origin: Origin
  start: number
  end: number | null
  stacks: [number, number][]
}

export interface SimulationWarning {
  actor: Actor
  origin: Origin
  message: string
}

export type CostResource = 'mana' | 'energy' | 'health' | 'none'

export interface MainStats {
  hp: number
  hp_regen: number  // per second
  resource: CostResource
  resource_max: number
  resource_regen: number  // per second
  ad: number
  ap: number
  armor: number
  mr: number
  attack_speed: number  // attacks per second
  bonus_attack_speed: number  // what scales with the champion's ratio, as a fraction
  ability_haste: number
  crit_chance: number
  move_speed: number
  heal_and_shield_power: number
  lethality: number
  armor_pen_percent: number
  magic_pen: number
  magic_pen_percent: number
  life_steal: number
  omnivamp: number
  attack_range: number
  tenacity: number
}

/** A champion's own values at its level; bonus = total - base, as the formulas' bonus_<stat> read it. */
export interface BaseStats {
  hp: number
  hp_regen: number
  resource_max: number
  resource_regen: number
  ad: number
  armor: number
  mr: number
  attack_speed: number
  move_speed: number
  attack_range: number
}

/** A champion's state from `tick` until its next snapshot. */
export interface StatSnapshot {
  actor: Actor
  tick: number
  current_hp: number
  current_resource: number
  shield: number
  stats: MainStats
}

export interface SimulationResponse {
  tick_rate: number
  damage: number
  ticks: number
  last_action_tick: number
  deaths: Record<Actor, number>
  effect_list: TickEvent[]
  warnings: SimulationWarning[]
  actions: ActionTiming[]
  statuses: StatusInterval[]
  buffs: BuffInterval[]
  stats: StatSnapshot[]  // per champion in tick order
}

/** The combo once per item of one side, without that item and its actions (POST /simulation/contribution). */
export interface ContributionResponse {
  items: ItemContribution[]  // in slot order, empty slots left out
  without_items: ContributionRun | null  // the side without any item; null when it has none
}

export interface ContributionRun {
  effect_list: TickEvent[]  // empty when the run failed
  actions: ActionTiming[]
  health_left: Record<Actor, number>  // per champion: health and shields at the fight's end, negative after a death
  error: { detail: string; code: string; error_id: string } | null
}

export interface ItemContribution extends ContributionRun {
  slot: ActionType
  item_id: string
}

/** A declared input with its bounds evaluated for the build (null = open). */
export interface ScenarioInput {
  name: string
  slot: ActionType  // a per-cast input's value goes into the `params` of this slot's actions
  origin: Origin
  description: string
  default: number | number[]
  min: number | null
  max: number | null
  per_cast: boolean
  many: boolean  // a list of values
  choices: string[]  // names of the values 0, 1, 2, ...
}

export interface SideSetup {
  stats: MainStats  // once the fight's start rules ran
  base: BaseStats
  inputs: ScenarioInput[]
}

export type SetupResponse = Record<Side, SideSetup>

export interface TooltipSegment {
  text: string
  style: string | null  // Riot's innermost tag: magicDamage, healing, keywordMajor, ...
  icon: string | null  // Riot's icon name (scaleAP) instead of text
  unknown: boolean  // a value only the game knows, shown as "?"
}

/** Lines of segments with the build's numbers; an empty line separates paragraphs. */
export interface Tooltip {
  lines: TooltipSegment[][]
}

/** One side's tooltips: abilities by slot (passive, q, …, extra abilities by key), the rest by the patch's `_id`. */
export interface TooltipResponse {
  abilities: Record<string, Tooltip>
  items: Record<string, Tooltip>
  runes: Record<string, Tooltip>
  summonerspells: Record<string, Tooltip>
}
