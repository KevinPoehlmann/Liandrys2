import type { ItemEntry } from './catalog'
import { search } from './search'

// What the item picker offers and how it groups and filters it.

export interface ItemGroup {
  label: string
  items: ItemEntry[]
}

// Picker sections from top to bottom (owner). Classes missing here are hidden: tower and minion items aren't bought,
// trinkets sit in their own slot, role quest rewards get the role quest slot, and the class "None" holds the
// champion-bound Gangplank upgrades (the step "Item and summoner spell picking" shows them to their champion).
const GROUPS: { label: string; classes: string[] }[] = [
  { label: 'Starter', classes: ['starter item'] },
  { label: 'Boots', classes: ['boots item'] },
  { label: 'Basic', classes: ['Basic'] },
  { label: 'Epic', classes: ['epic item'] },
  { label: 'Legendary', classes: ['legendary item', 'masterwork item'] },
  { label: 'Consumable', classes: ['consumable item', 'advanced consumable item'] },
  { label: 'Other', classes: ['distributed item'] }
]

export interface StatFilter {
  key: string
  label: string
  stats: string[]  // an item matches with any of them; flat and percent variants count as one, like the in-game shop
}

export const ACTIVE_FILTER = 'active'

const STAT_FILTERS: StatFilter[] = [
  { key: 'ad', label: 'Attack damage', stats: ['ad'] },
  { key: 'as', label: 'Attack speed', stats: ['attackspeed'] },
  { key: 'crit', label: 'Critical strike', stats: ['critical strike chance percent', 'crit_damage'] },
  { key: 'armorpen', label: 'Armor penetration', stats: ['lethality', 'armor penetration percent'] },
  { key: 'ap', label: 'Ability power', stats: ['ap'] },
  { key: 'magicpen', label: 'Magic penetration', stats: ['magic penetration', 'magic penetration percent'] },
  { key: 'haste', label: 'Ability haste', stats: ['ability haste'] },
  { key: 'mana', label: 'Mana', stats: ['mana', 'mana_regen', 'base mana regen percent'] },
  { key: 'hp', label: 'Health', stats: ['hp', 'health percent', 'hp_regen', 'base health regen percent'] },
  { key: 'armor', label: 'Armor', stats: ['armor'] },
  { key: 'mr', label: 'Magic resist', stats: ['mr'] },
  { key: 'vamp', label: 'Life steal and omnivamp', stats: ['life steal percent', 'omnivamp percent'] },
  { key: 'healshield', label: 'Heal and shield power', stats: ['heal and shield power percent'] },
  { key: 'ms', label: 'Move speed', stats: ['movementspeed', 'move speed percent'] },
  { key: 'tenacity', label: 'Tenacity and slow resist', stats: ['tenacity percent', 'slow resist percent'] },
  { key: ACTIVE_FILTER, label: 'Has an active', stats: [] }
]

const pickable = (item: ItemEntry) => GROUPS.some(group => group.classes.includes(item.class_))

const matches = (item: ItemEntry, filter: StatFilter) =>
  filter.key === ACTIVE_FILTER ? item.active : filter.stats.some(stat => (item.stats[stat] ?? 0) !== 0)

/** The filters at least one pickable item matches, so the picker shows no dead buttons. */
export function availableFilters(items: ItemEntry[]): StatFilter[] {
  const shown = items.filter(pickable)
  return STAT_FILTERS.filter(filter => shown.some(item => matches(item, filter)))
}

/** The pickable items in sections, cheapest first; an item must match the query and every chosen filter. */
export function itemGroups(items: ItemEntry[], query: string, filterKeys: string[]): ItemGroup[] {
  const filters = STAT_FILTERS.filter(filter => filterKeys.includes(filter.key))
  const wanted = items.filter(item => pickable(item) && filters.every(filter => matches(item, filter)))
  const found = new Set(search(wanted, query, item => [item.name]))
  return GROUPS
    .map(group => ({
      label: group.label,
      items: wanted
        .filter(item => found.has(item) && group.classes.includes(item.class_))
        .sort((a, b) => a.gold - b.gold || a.name.localeCompare(b.name))
    }))
    .filter(group => group.items.length)
}

/** The best hit for Enter: what the search ranks first (a name starting with the query beats one containing it). */
export function bestMatch(items: ItemEntry[], query: string, filterKeys: string[]): ItemEntry | null {
  const shown = itemGroups(items, query, filterKeys).flatMap(group => group.items)
  return search(shown, query, item => [item.name])[0] ?? null
}

/** The next empty slot after `slot`, wrapping around; null when every slot is full. */
export function nextEmptySlot(slots: (string | null)[], slot: number): number | null {
  for (let step = 1; step <= slots.length; step++) {
    const next = (slot + step) % slots.length
    if (slots[next] === null) return next
  }
  return null
}

export function totalGold(slots: (string | null)[], items: ItemEntry[]): number {
  return slots.reduce((sum, id) => sum + (items.find(item => item.item_id === id)?.gold ?? 0), 0)
}

const STAT_NAMES: Record<string, string> = {
  ad: 'Attack damage', ap: 'Ability power', hp: 'Health', 'health percent': 'Health', mana: 'Mana',
  armor: 'Armor', mr: 'Magic resist', 'ability haste': 'Ability haste', attackspeed: 'Attack speed',
  'bonus attackspeed': 'Attack speed', 'critical strike chance percent': 'Critical strike chance',
  crit_damage: 'Critical strike damage', lethality: 'Lethality', 'armor penetration percent': 'Armor penetration',
  'magic penetration': 'Magic penetration', 'magic penetration percent': 'Magic penetration',
  hp_regen: 'Health regen per second', 'base health regen percent': 'Base health regen',
  mana_regen: 'Mana regen per second', 'base mana regen percent': 'Base mana regen',
  movementspeed: 'Move speed', 'move speed percent': 'Move speed', 'life steal percent': 'Life steal',
  'omnivamp percent': 'Omnivamp', 'heal and shield power percent': 'Heal and shield power',
  'tenacity percent': 'Tenacity', 'slow resist percent': 'Slow resist'
}

// Stored as fractions (0.25 = 25 %); the rest are flat.
const isPercent = (stat: string) => stat.endsWith('percent') || ['attackspeed', 'bonus attackspeed', 'crit_damage'].includes(stat)

/** An item's stats as the shop writes them: "+25% Attack speed", "+65 Attack damage". */
export function statLines(stats: Record<string, number>): string[] {
  return Object.entries(stats)
    .filter(([, value]) => value !== 0)
    .map(([stat, value]) => {
      const amount = isPercent(stat) ? `${Number((value * 100).toFixed(1))}%` : `${Number(value.toFixed(2))}`
      return `+${amount} ${STAT_NAMES[stat] ?? stat}`
    })
}
