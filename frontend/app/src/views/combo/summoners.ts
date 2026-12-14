import type { ItemEntry, SummonerEntry } from './catalog'

export const SMITE = 'SummonerSmite'
const FLASH = 'SummonerFlash'

/** An upgrade counts as its base spell: Unleashed and Primal Smite are Smite. */
export const baseKey = (spells: SummonerEntry[], key: string) => spells.find(spell => spell.key === key)?.upgrade_of ?? key

/** Puts a summoner spell into a slot; one that sits in the other slot (or its base or upgrade) swaps places, so no
 *  spell is taken twice (like in the client). */
export function pickSpell(spells: (string | null)[], slot: number, key: string,
  same: (a: string, b: string) => boolean = (a, b) => a === b): (string | null)[] {
  const picked = [...spells]
  const other = picked.findIndex((held, index) => index !== slot && held !== null && same(held, key))
  if (other !== -1) picked[other] = picked[slot]
  picked[slot] = key
  return picked
}

export interface SpellOption {
  spell: SummonerEntry
  pet: ItemEntry | null  // Primal Smite's pet
  reward: ItemEntry | null  // Primal Smite's jungle quest reward: the pet has grown into it
}

const isPet = (item: ItemEntry | null) => item?.requirements.summoner_spell === SMITE

/** The picker's spells. Smite's upgrades grow with a jungle pet, so only a jungler gets them; the three Primal Smites
 *  come by pet name. */
export function spellOptions(spells: SummonerEntry[], items: ItemEntry[], jungle: boolean): SpellOption[] {
  return spells
    .filter(spell => jungle || !spell.upgrade_of)
    .map(spell => ({
      spell,
      pet: items.find(item => spell.pet && item.item_id === spell.pet) ?? null,
      reward: items.find(item => spell.pet && item.role === 'jungle' && item.pet === spell.pet) ?? null
    }))
    .sort((a, b) => a.spell.name.localeCompare(b.spell.name) || (a.pet?.name ?? '').localeCompare(b.pet?.name ?? ''))
}

/** Why a jungler can't put `option` (null: nothing) into `slot`, with the backend's sentences (role_quest.py). */
export function jungleBlocker(option: SpellOption | null, slot: number, selected: (string | null)[], spells: SummonerEntry[],
  items: (ItemEntry | null)[]): string | null {
  const isSmite = (key: string | null) => key !== null && baseKey(spells, key) === SMITE
  if (isSmite(selected[slot]) && !isSmite(option?.spell.key ?? null)) return 'A jungler needs Smite'
  if (!option?.spell.upgrade_of) return null
  if (option.spell.pet) return option.reward ? null : `No jungle quest reward for ${option.pet?.name ?? 'this pet'}`
  return items.some(isPet) ? null : `${option.spell.name} needs a jungle pet in the items`
}

/** What's wrong with a held spell after the items changed: Unleashed Smite stays, marked, when its pet goes. */
export function spellProblem(spell: SummonerEntry | null, items: (ItemEntry | null)[]): string | null {
  return spell?.upgrade_of && !spell.pet && !items.some(isPet) ? `${spell.name} needs a jungle pet in the items` : null
}

/** A jungler can't do without Smite: it goes into an empty slot, else the one without Flash. */
export function withSmite(selected: (string | null)[], spells: SummonerEntry[]): (string | null)[] {
  if (selected.some(key => key !== null && baseKey(spells, key) === SMITE)) return selected
  const empty = selected.indexOf(null)
  const slot = empty !== -1 ? empty : selected[1] === FLASH ? 0 : 1
  return selected.map((key, index) => index === slot ? SMITE : key)
}

/** Without the jungle role Smite's upgrades go back to Smite: they grew with the jungle pet. */
export const withoutUpgrades = (selected: (string | null)[], spells: SummonerEntry[]) =>
  selected.map(key => key !== null && baseKey(spells, key) !== key ? baseKey(spells, key) : key)
