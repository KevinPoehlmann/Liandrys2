// What the editor page shows per document type: its tabs (one per container), the raw sources next to each form,
// and the loader-owned facts shown read-only.
import { isObject } from './schema'
import type { Json, JsonObject } from './schema'

export interface EditorTab {
  id: string
  label: string
  field: string | null  // the document field the form edits; null for the facts tab
  index?: number  // one entry of a list field (an extra ability)
  slot: string | null  // the container whose named values its formulas read bare
  raw: string[]  // keys of `GET /admin/<type>/{id}/raw` shown next to the form
  texts: JsonObject | null  // whose tooltip and changes are shown next to the form
}

// What `GET /admin/<type>/{id}/raw` returns per container (models/raw_source.py).
export interface RawSource {
  wiki: { title: string, revision_id: number, text: string }[]
  wiki_data: JsonObject
  record: JsonObject
  texts: { label: string, text: string }[]  // the wiki's descriptions and notes, readable (loader/wiki_text.py)
}

export interface EditorType {
  title: string
  idField: string
  facts: string[]
  factsTab: string | null  // without a tab the facts sit in the header
  tabs: (document: JsonObject) => EditorTab[]
}

const CHAMPION_STATS = [
  'range_type', 'adaptive_type', 'resource_type', 'hp', 'hp_per_lvl', 'ad', 'ad_per_lvl', 'mana', 'mana_per_lvl',
  'movementspeed', 'armor', 'armor_per_lvl', 'mr', 'mr_per_lvl', 'attackrange', 'hp_regen', 'hp_regen_per_lvl',
  'mana_regen', 'mana_regen_per_lvl', 'attackspeed', 'attackspeed_ratio', 'attackspeed_per_lvl', 'crit_damage',
  'attack_windup', 'windup_modifier', 'missile_speed',
]

const objectAt = (document: JsonObject, field: string): JsonObject | null =>
  isObject(document[field]) ? document[field] as JsonObject : null

const factsTab = (label: string, document: JsonObject, raw: string[] = []): EditorTab =>
  ({ id: 'facts', label, field: null, slot: null, raw, texts: document })

function championTabs(champion: JsonObject): EditorTab[] {
  const slots = ['passive', 'q', 'w', 'e', 'r'].map(slot => ({
    id: slot, label: slot === 'passive' ? 'Passive' : slot.toUpperCase(), field: slot, slot, raw: [slot],
    texts: objectAt(champion, slot),
  }))
  // Extra abilities have no raw data and no values of their own yet (ROADMAP), so their formulas always prefix.
  const extras = Array.isArray(champion.extra_abilities) ? champion.extra_abilities : []
  const extraTabs = extras.map((extra, index) => ({
    id: `x${index + 1}`, label: extraLabel(extra, index), field: 'extra_abilities', index, slot: null, raw: [],
    texts: isObject(extra) ? extra : null,
  }))
  return [factsTab('Stats', champion), ...slots, ...extraTabs]
}

function extraLabel(extra: Json, index: number): string {
  const name = isObject(extra) ? extra.name || extra.key : null
  return typeof name === 'string' ? name : `Extra ${index + 1}`
}

// An item's values and tooltip are shared by its active and passives, so every tab shows the item's texts.
const itemTabs = (item: JsonObject): EditorTab[] => [
  factsTab('Item', item, ['item']),
  { id: 'active', label: 'Active', field: 'active', slot: null, raw: ['active', 'item'], texts: item },
  { id: 'passives', label: 'Passives', field: 'passives', slot: null, raw: ['item'], texts: item },
]

const singleTab = (field: string, label: string) => (document: JsonObject): EditorTab[] =>
  [{ id: field, label, field, slot: null, raw: [field], texts: objectAt(document, field) }]

export const EDITOR_TYPES: Record<string, EditorType> = {
  champion: { title: 'Champion', idField: 'champion_id', facts: CHAMPION_STATS, factsTab: 'Stats', tabs: championTabs },
  item: {
    title: 'Item', idField: 'item_id', factsTab: 'Item', tabs: itemTabs,
    facts: ['gold', 'class_', 'maps', 'from_', 'into', 'stats', 'masterwork', 'limitations', 'requirements'],
  },
  rune: { title: 'Rune', idField: 'rune_id', facts: ['tree', 'row', 'slot'], factsTab: null, tabs: singleTab('passive', 'Passive') },
  summonerspell: {
    title: 'Summoner Spell', idField: 'key', facts: ['maps'], factsTab: null, tabs: singleTab('ability', 'Ability'),
  },
}

// The value a tab's form edits; undefined for the facts tab.
export function tabValue(document: JsonObject | null, tab: EditorTab): Json | undefined {
  if (!document || tab.field === null) return undefined
  const value = document[tab.field]
  return tab.index === undefined ? value : Array.isArray(value) ? value[tab.index] : undefined
}

export function withTabValue(document: JsonObject, tab: EditorTab, value: Json): JsonObject {
  if (tab.field === null) return document
  if (tab.index === undefined) return { ...document, [tab.field]: value }
  const list = Array.isArray(document[tab.field]) ? document[tab.field] as Json[] : []
  return { ...document, [tab.field]: list.map((entry, i) => i === tab.index ? value : entry) }
}

// The containers behind the tabs (a list tab holds several), whose `validated` the server combines into the document's.
export function containersOf(document: JsonObject | null, tabs: EditorTab[]): JsonObject[] {
  return tabs.flatMap(tab => {
    const value = tabValue(document, tab)
    return (Array.isArray(value) ? value : [value]).filter(isObject)
  })
}
