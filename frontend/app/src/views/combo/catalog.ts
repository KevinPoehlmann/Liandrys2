import basicAttackIcon from '@/assets/basic_attack.png'
import dummyIcon from '@/assets/target_dummy.svg'
import { buildUrl, getJson } from '@/utils/fetch'
import type { RankRules, Slot } from '@/utils/abilityPoints'
import type { ActionType, Origin } from './api'
import type { ChampionClass, Position } from './championFilter'
import { STAT_ICONS } from './statIcons'
import type { Build, Catalog } from './variant'

// One patch's lists from the user API (the Short<Type> models), and what the combo shows for a slot.

export interface Image {
  full: string
  group: string
}

export interface AbilityEntry extends RankRules {
  name: string
  image: Image
  stage_images: (Image | null)[]  // per stage its own icon, null shows the ability's
}

export interface ChampionEntry {
  _id: string
  champion_id: string
  key: string
  name: string
  positions: Position[]  // main position first
  classes: ChampionClass[]  // main class first
  range_type: 'Melee' | 'Ranged'
  image: Image
  splash?: Image | null
  passive?: { name: string; image: Image } | null
  q: AbilityEntry
  w: AbilityEntry
  e: AbilityEntry
  r: AbilityEntry
}

export interface ItemEntry {
  _id: string
  item_id: string
  name: string
  gold: number  // the total cost
  from_: string[]  // its components' item ids, one entry per piece
  into: string[]  // the item ids it builds into
  class_: string
  shop_classes: ChampionClass[]  // the in-game shop's class tabs that show it
  role: Position | null  // the role quest a reward belongs to
  pet: string | null  // a jungle reward's pet (item id): the reward is that pet's upgraded Smite
  active: boolean
  stats: Record<string, number>  // percent stats as fractions (0.25 = 25 %)
  limit_groups: Record<string, number>  // group id: how many of the group a build may hold
  requirements: ItemRequirements
  image: Image
}

/** What the shop asks before it sells an item (CommunityDragon's fields); `text` is the wiki's sentence. */
export interface ItemRequirements {
  champion: string | null  // CDragon's spelling ("FiddleSticks"), compared without case to `champion_id`
  role_quest: Position | null
  summoner_spell: string | null  // a summoner spell's key: the jungle pets need SummonerSmite
  level: number
  ranged: boolean
  text: string
}

export interface SummonerEntry {
  _id: string
  key: string
  name: string
  upgrade_of: string | null  // Unleashed and Primal Smite: "SummonerSmite"
  pet: string | null  // Primal Smite's pet (its item id)
  image: Image
}

export interface RuneEntry {
  _id: string
  rune_id: number
  tree_id: number
  row: number
  slot: number  // the position in its row
  name: string
  image: Image
}

export interface RuneTreeEntry {
  name: string
  image: Image
}

export interface PatchData extends Catalog {
  champions: ChampionEntry[]
  items: ItemEntry[]
  summonerspells: SummonerEntry[]
  runes: RuneEntry[]
  runeTrees: Record<string, RuneTreeEntry>  // by tree id
}

export const imageUrl = (image: Image) => `images/${image.group}/${image.full}`

export const DUMMY_NAME = 'Target Dummy'
export const DUMMY_HEALTH = 1000

export interface Unit {
  name: string
  icon: string
  splash: string | null
}

/** Who stands on a side: its champion, the target dummy, or null while nothing is picked. */
export function unitOf(build: Build, data: PatchData | null): Unit | null {
  if (build.dummy) return { name: DUMMY_NAME, icon: dummyIcon, splash: null }
  const champion = data?.champions.find(c => c.champion_id === build.championId)
  if (!champion) return null
  return { name: champion.name, icon: imageUrl(champion.image), splash: champion.splash ? imageUrl(champion.splash) : null }
}

export async function loadPatch(patch: string): Promise<PatchData> {
  const map = 'SR'
  const [champions, items, runes, runeTrees, summonerspells] = await Promise.all([
    getJson<ChampionEntry[]>(buildUrl('/champion/all', patch), `load the champions for patch ${patch}`),
    getJson<ItemEntry[]>(buildUrl('/item/all', patch, { map }), `load the items for patch ${patch}`),
    getJson<RuneEntry[]>(buildUrl('/rune/all', patch), `load the runes for patch ${patch}`),
    getJson<Record<string, RuneTreeEntry>>(buildUrl('/rune/trees', patch), `load the rune trees for patch ${patch}`),
    getJson<SummonerEntry[]>(buildUrl('/summonerspell/all', patch, { map }), `load the summoner spells for patch ${patch}`)
  ])
  return { champions, items, runes, runeTrees, summonerspells }
}

export interface SlotInfo {
  slot: ActionType
  name: string
  icon: string | null
  stageIcons: (string | null)[]  // per stage of a recast ability; null shows `icon`
  rank: number | null  // ability points in Q/W/E/R; null for slots without ranks
  maxRank: number
}

export const stageIcon = (info: SlotInfo, stage: number) => info.stageIcons[stage] ?? info.icon

const RANKED: Slot[] = ['q', 'w', 'e', 'r']

export function slotInfo(slot: ActionType, build: Build, data: PatchData): SlotInfo {
  const plain = (name: string, icon: string | null): SlotInfo => ({ slot, name, icon, stageIcons: [], rank: null, maxRank: 0 })
  const champion = data.champions.find(c => c.champion_id === build.championId)
  if (slot === 'ba') return plain('Attack', basicAttackIcon)
  if (champion && (RANKED as string[]).includes(slot)) {
    const ability = champion[slot as Slot]
    return {
      slot, name: ability.name, icon: imageUrl(ability.image),
      stageIcons: ability.stage_images.map(image => (image ? imageUrl(image) : null)),
      rank: build.abilityPoints[slot as Slot], maxRank: ability.maxrank
    }
  }
  if (slot === 's1' || slot === 's2') {
    const spell = data.summonerspells.find(s => s.key === build.summonerspells[Number(slot[1]) - 1])
    return plain(spell?.name ?? slot.toUpperCase(), spell ? imageUrl(spell.image) : null)
  }
  if (/^i\d$/.test(slot) || slot === 'rq') {
    const id = slot === 'rq' ? build.roleQuest : build.items[Number(slot[1]) - 1]
    const item = data.items.find(i => i.item_id === id)
    return plain(item?.name ?? slot.toUpperCase(), item ? imageUrl(item.image) : null)
  }
  return plain(slot.toUpperCase(), null)
}

export interface SourceInfo {
  name: string
  icon: string
}

const VAMP_ICONS: Record<string, string> = { 'life steal': 'vamp', omnivamp: 'omnivamp' }

/** The name and icon of a result's origin in a side's build; null when it has none. Items, runes and summoner spells
 * come by name. */
export function originInfo(origin: Origin, build: Build, data: PatchData): SourceInfo | null {
  const { kind, name } = origin
  const champion = data.champions.find(c => c.champion_id === build.championId)
  const slot = name.toLowerCase()
  const named = (entry: { name: string; image: Image } | null | undefined, suffix = '') =>
    entry ? { name: entry.name + suffix, icon: imageUrl(entry.image) } : null
  switch (kind) {
    case 'attack': return { name: 'Attack', icon: basicAttackIcon }
    case 'passive': return named(champion?.passive, ' (passive)')
    case 'ability': return (RANKED as string[]).includes(slot) ? named(champion?.[slot as Slot], ` (${name})`) : null
    case 'summoner': return named(data.summonerspells.find(s => s.name === name))
    case 'item': {
      const items = data.items.filter(i => i.name === name)
      return named(items.find(i => build.items.includes(i.item_id)) ?? items[0])
    }
    case 'rune': return named(data.runes.find(r => r.name === name))
    case 'vamp': return VAMP_ICONS[name] ? { name, icon: STAT_ICONS[VAMP_ICONS[name]] } : null
    default: return null
  }
}

/** What the palette offers: attack, abilities, the summoner spells in the build, and items with an active. */
export function paletteSlots(build: Build, data: PatchData): SlotInfo[] {
  if (build.dummy) return []  // the dummy doesn't act
  const slots: ActionType[] = ['ba', 'q', 'w', 'e', 'r']
  build.summonerspells.forEach((key, i) => { if (key) slots.push(`s${i + 1}` as ActionType) })
  build.items.forEach((key, i) => {
    if (data.items.find(item => item.item_id === key)?.active) slots.push(`i${i + 1}` as ActionType)
  })
  if (data.items.find(item => item.item_id === build.roleQuest)?.active) slots.push('rq')
  return slots.map(slot => slotInfo(slot, build, data))
}
