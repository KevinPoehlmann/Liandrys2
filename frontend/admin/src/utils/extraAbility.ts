// Adding and removing a champion's extra abilities (Nidalee's cougar form) from the editor's tab bar. The editor sets
// what the loader can't know (key, rank_from, maxrank, which spell); the save brings the spell's name, tooltip and values.
import { isObject } from './schema'
import type { Json, JsonObject } from './schema'

// What `GET /admin/champion/{id}/spells` returns (models/raw_source.py). `name` is '' for a spell without a display
// name (Aphelios' weapon Qs).
export interface SpellChoice { spell: string, name: string, icon: string | null }

// `name` is the editor's, for an extra ability whose spell has none: the loader finds the wiki page by it.
export interface ExtraChoice { key: string, name: string, rankFrom: string, maxrank: number, choice: SpellChoice | null }

export const RANK_SLOTS = ['q', 'w', 'e', 'r']
// The raw data is keyed by slot and by extra key, so a key can't be a slot's name.
const RESERVED = new Set(['passive', ...RANK_SLOTS])
const KEY = /^[a-z][a-z0-9_]*$/

export const extrasOf = (champion: JsonObject): JsonObject[] =>
  (Array.isArray(champion.extra_abilities) ? champion.extra_abilities : []).filter(isObject)

// Riot names a form first and the other form second: "Takedown / Javelin Toss" → "takedown".
export const suggestedKey = (name: string): string =>
  (name.split(' / ')[0] ?? '').trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')

export function keyProblem(champion: JsonObject, key: string): string | null {
  if (!KEY.test(key)) return 'Lower case letters, digits and _, starting with a letter'
  if (RESERVED.has(key)) return `"${key}" is a slot`
  if (extrasOf(champion).some(extra => extra.key === key)) return `"${key}" is taken`
  return null
}

export const choiceLabel = (choice: SpellChoice): string =>
  choice.name ? `${choice.name} (${choice.spell})` : `${choice.spell} (no name)`

export const unusedChoices = (choices: SpellChoice[], champion: JsonObject): SpellChoice[] =>
  choices.filter(choice => !extrasOf(champion).some(extra => extra.spell === choice.spell))

// `blank` is an extra ability with the schema's defaults. Its image is the spell's own icon if the champion has it,
// else the slot it ranks with; the loader keeps it pointed to `icon` every patch.
export function newExtraAbility(blank: JsonObject, champion: JsonObject, extra: ExtraChoice): JsonObject {
  const icons = isObject(champion.icons) ? champion.icons : {}
  const icon = extra.choice?.icon ?? null
  const rankSlot = champion[extra.rankFrom]
  const image: Json | undefined = (icon !== null ? icons[icon] : undefined)
    ?? (isObject(rankSlot) ? rankSlot.image : undefined) ?? blank.image
  // A spell brings `cooldownTime` and `mana` like Q/W/E/R, so the loader's first structure fits (initial_structure).
  const structure: JsonObject = extra.choice ? { cost: 'mana', cooldown: 'cooldownTime' } : {}
  return {
    ...blank, ...structure, name: extra.choice?.name || extra.name || extra.key, key: extra.key, rank_from: extra.rankFrom,
    maxrank: extra.maxrank, icon, spell: extra.choice?.spell ?? null, image: image ?? null,
  }
}

export const withoutExtra = (champion: JsonObject, key: string): JsonObject =>
  ({ ...champion, extra_abilities: extrasOf(champion).filter(extra => extra.key !== key) })
