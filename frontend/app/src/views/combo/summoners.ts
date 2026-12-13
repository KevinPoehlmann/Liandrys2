import type { ItemEntry, SummonerEntry } from './catalog'

/** Puts a summoner spell into a slot; one that sits in the other slot swaps places, so no spell is taken twice
 *  (like in the client). */
export function pickSpell(spells: (string | null)[], slot: number, key: string): (string | null)[] {
  const picked = [...spells]
  const other = picked.indexOf(key)
  if (other !== -1 && other !== slot) picked[other] = picked[slot]
  picked[slot] = key
  return picked
}

export const SMITE = 'SummonerSmite'
const FLASH = 'SummonerFlash'

export interface SpellOption {
  id: string  // unique in the picker
  spell: SummonerEntry
  reward: ItemEntry | null  // a jungler's Smite: the jungle quest's reward, the upgrade of `pet`
  pet: ItemEntry | null
}

/** The picker's spells. A jungler's Smite is upgraded by the pet it grew from, so it comes once per jungle reward and
 *  picking it picks the reward. */
export function spellOptions(spells: SummonerEntry[], items: ItemEntry[], jungle: boolean): SpellOption[] {
  const petOf = (reward: ItemEntry) => items.find(item => item.item_id === reward.pet) ?? null
  const smites = (spell: SummonerEntry) => items
    .filter(item => item.role === 'jungle' && item.pet)
    .map(reward => ({ id: `${spell.key}:${reward.item_id}`, spell, reward, pet: petOf(reward) }))
    .sort((a, b) => (a.pet?.name ?? '').localeCompare(b.pet?.name ?? ''))
  return spells.flatMap<SpellOption>(spell => {
    const variants = spell.key === SMITE && jungle ? smites(spell) : []
    return variants.length ? variants : [{ id: spell.key, spell, reward: null, pet: null }]
  })
}

/** A jungler can't do without Smite: it goes into an empty slot, else the one without Flash. */
export function withSmite(spells: (string | null)[]): (string | null)[] {
  if (spells.includes(SMITE)) return spells
  const empty = spells.indexOf(null)
  const slot = empty !== -1 ? empty : spells[1] === FLASH ? 0 : 1
  return spells.map((key, index) => index === slot ? SMITE : key)
}
