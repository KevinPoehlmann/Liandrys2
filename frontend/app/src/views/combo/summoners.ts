/** Puts a summoner spell into a slot; one that sits in the other slot swaps places, so no spell is taken twice
 *  (like in the client). */
export function pickSpell(spells: (string | null)[], slot: number, key: string): (string | null)[] {
  const picked = [...spells]
  const other = picked.indexOf(key)
  if (other !== -1 && other !== slot) picked[other] = picked[slot]
  picked[slot] = key
  return picked
}
