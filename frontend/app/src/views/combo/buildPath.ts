import type { ItemEntry } from './catalog'
import { BOOTS_SLOT, slotForPick } from './equipment'

// Items build into each other: the shop shows an item's build path, and buying it uses up the components the build holds.

export interface BuildNode {
  item: ItemEntry
  slot: number | null  // the build's slot holding this component; null: still to buy
  parts: BuildNode[]
}

type ItemsById = Map<string, ItemEntry>
type Slots = (string | null)[]

export const byId = (items: ItemEntry[]): ItemsById => new Map(items.map(item => [item.item_id, item]))

/** The item with its components, each held one matched to its slot once; a held component's own parts are done with. */
export function buildPath(item: ItemEntry, slots: Slots, items: ItemsById): BuildNode {
  const left = [...slots]
  const partsOf = (whole: ItemEntry, held: boolean): BuildNode[] => whole.from_
    .map(id => items.get(id))
    .filter((part): part is ItemEntry => !!part)
    .map(part => {
      const slot = held ? -1 : left.indexOf(part.item_id)
      if (slot !== -1) left[slot] = null
      return { item: part, slot: slot === -1 ? null : slot, parts: partsOf(part, held || slot !== -1) }
    })
  return { item, slot: null, parts: partsOf(item, false) }
}

const heldSlots = (node: BuildNode): number[] =>
  [...(node.slot === null ? [] : [node.slot]), ...node.parts.flatMap(heldSlots)]

export interface Purchase {
  slots: Slots  // the build without the used components, before the item is in
  slot: number  // where the item goes: its first component's slot, else the first empty one
}

/** What buying `item` does to the build like in the game, or null when no slot is free for it. */
export function purchase(item: ItemEntry, slots: Slots, items: ItemsById, roleQuest: ItemEntry | null): Purchase | null {
  const used = heldSlots(buildPath(item, slots, items)).sort((a, b) => a - b)
  const left = slots.map((id, slot) => used.includes(slot) ? null : id)
  const free = used[0] ?? left.slice(0, BOOTS_SLOT).indexOf(null)
  const slot = slotForPick(item, free === -1 ? 0 : free, left, roleQuest)
  return left[slot] === null ? { slots: left, slot } : null
}
