import type { ChampionEntry, ItemEntry } from './catalog'
import type { Position } from './championFilter'

// The backend's rules (simulation/equipment.py and role_quest.py) with its sentences, so the shop can grey out what
// the build can't take before the simulation refuses it. The backend stays the one that decides.

export const ITEM_SLOTS = 7
export const BOOTS_SLOT = 6  // i7, the bot lane quest's slot for boots
export const LEVEL_CAP = 18
const QUEST_LEVEL_CAP = 20  // with the top lane quest's reward

const BOOTS = 'boots item'
const ROLE_QUEST = 'role quest item'
const SMITE = 'SummonerSmite'

// The jungle pets need Smite; once the jungle quest is done, a pet has grown into the upgraded Smite and left.
const isPet = (item: ItemEntry | undefined) => item?.requirements.summoner_spell === SMITE

export interface Wearer {
  champion: Pick<ChampionEntry, 'champion_id' | 'range_type'> | null  // null: the target dummy
  level: number
  role: Position | null
  roleQuest: ItemEntry | null
  summonerspells: (string | null)[]  // their base keys: Unleashed Smite is Smite
}

type Slots = (ItemEntry | null)[]

export const levelCap = (roleQuest: ItemEntry | null) => roleQuest?.role === 'top' ? QUEST_LEVEL_CAP : LEVEL_CAP

/** 6 slots, 7 with the bot lane quest's reward or while boots still sit in the 7th slot without it. */
export const shownSlots = (items: (string | null)[], roleQuest: ItemEntry | null) =>
  roleQuest?.role === 'bot' || items[BOOTS_SLOT] ? ITEM_SLOTS : BOOTS_SLOT

/** Other champions' items aren't in their shop at all, the dummy is no champion, and the jungle pets are a jungler's. */
export const inShop = (item: ItemEntry, wearer: Wearer) =>
  (!item.requirements.champion || item.requirements.champion.toLowerCase() === wearer.champion?.champion_id.toLowerCase())
  && (!isPet(item) || wearer.role === 'jungle')

/** Why `item` can't go into `slot` of this build, or null. The item in that slot now doesn't count. */
export function pickBlocker(item: ItemEntry, slot: number, items: Slots, wearer: Wearer): string | null {
  const build = items.map((held, index) => index === slot ? item : held)
  return slotError(item, slot, wearer) ?? groupError(build, item) ?? requirementError(item, wearer)
}

/** What's wrong with each slot of the build, or null; a slot stays filled, so nothing vanishes unnoticed. */
export function slotProblems(items: Slots, wearer: Wearer): (string | null)[] {
  return items.map((item, slot) => item && (slotError(item, slot, wearer) ?? groupError(items, item) ?? requirementError(item, wearer)))
}

function slotError(item: ItemEntry, slot: number, wearer: Wearer): string | null {
  if (slot !== BOOTS_SLOT) return null
  if (wearer.roleQuest?.role !== 'bot') return "The 7th item slot needs the bot lane quest's reward"
  return item.class_ === BOOTS ? null : `${item.name} isn't boots; the 7th item slot takes only boots`
}

// Only the groups of `item`: a full group of other items is their slots' problem.
function groupError(items: Slots, item: ItemEntry): string | null {
  for (const [group, limit] of Object.entries(item.limit_groups)) {
    const members = items.filter((held): held is ItemEntry => !!held && group in held.limit_groups)
    if (limit > 0 && members.length > limit) {
      const names = [...new Set(members.map(member => member.name))]
      return names.length === 1 ? `Only ${limit} ${names[0]} per build` : `Only ${limit} of ${names.join(', ')} per build`
    }
  }
  return null
}

function requirementError(item: ItemEntry, wearer: Wearer): string | null {
  const needs = item.requirements
  const champion = wearer.champion
  if (!champion) return null  // the dummy has no champion, quest or summoner spells of its own
  if (needs.champion && needs.champion.toLowerCase() !== champion.champion_id.toLowerCase()) {
    return `${item.name} is only for ${needs.champion}`
  }
  if (needs.role_quest && wearer.roleQuest?.role !== needs.role_quest) {
    return `${item.name} needs the ${questName(needs.role_quest)} quest's reward`
  }
  if (isPet(item) && wearer.roleQuest?.role === 'jungle') return `The jungle quest's reward replaced ${item.name}`
  if (needs.summoner_spell && !wearer.summonerspells.includes(needs.summoner_spell)) {
    return `${item.name} needs the summoner spell ${needs.summoner_spell.replace(/^Summoner/, '')}`
  }
  if (wearer.level < needs.level) return `${item.name} needs level ${needs.level}`
  if (needs.ranged && champion.range_type !== 'Ranged') return `${item.name} is only for ranged champions`
  return null
}

const questName = (role: Position) => ['top', 'mid', 'bot'].includes(role) ? `${role} lane` : role

/** The reward a role's quest gives; the role picker hides top's Teleport upgrade and takes the first by id. The jungle's
 *  comes with Primal Smite instead (summoners.ts). */
export function questReward(items: ItemEntry[], role: Position | null): ItemEntry | null {
  const rewards = items.filter(item => item.class_ === ROLE_QUEST && item.role === role)
  return rewards.sort((a, b) => a.item_id.localeCompare(b.item_id))[0] ?? null
}

/** The item slots after the role quest changed, like in the game: the bot lane's reward moves the boots into the 7th
 *  slot, losing it moves them back into a free slot (they stay, marked, when none is free); the jungle's takes the pet. */
export function slotsForQuest(slots: (string | null)[], items: ItemEntry[], role: Position | null): (string | null)[] {
  const itemOf = (id: string | null) => items.find(item => item.item_id === id)
  const moved = role === 'jungle' ? slots.map(id => isPet(itemOf(id)) ? null : id) : [...slots]
  const isBoots = (id: string | null) => itemOf(id)?.class_ === BOOTS
  if (role === 'bot' && !moved[BOOTS_SLOT]) {
    const boots = moved.findIndex((id, slot) => slot < BOOTS_SLOT && isBoots(id))
    if (boots !== -1) [moved[boots], moved[BOOTS_SLOT]] = [null, moved[boots]]
  } else if (role !== 'bot' && moved[BOOTS_SLOT]) {
    const free = moved.findIndex((id, slot) => slot < BOOTS_SLOT && id === null)
    if (free !== -1) [moved[free], moved[BOOTS_SLOT]] = [moved[BOOTS_SLOT], null]
  }
  return moved
}

/** Where a picked item goes: boots into the empty 7th slot while the bot lane's reward holds it, else `slot`. */
export function slotForPick(item: ItemEntry, slot: number, slots: (string | null)[], roleQuest: ItemEntry | null): number {
  const bootsSlotFree = roleQuest?.role === 'bot' && !slots[BOOTS_SLOT]
  return item.class_ === BOOTS && bootsSlotFree && slot < BOOTS_SLOT ? BOOTS_SLOT : slot
}
