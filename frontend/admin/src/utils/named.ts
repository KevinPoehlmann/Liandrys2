// The loader's named values (`BaseDamage`, `q.TumbleCDReduction`) and the buffs a document defines, for the formula
// and buff widgets. Mirrors how the simulation resolves names (simulation/formula.py, character.py).
import { isObject } from './schema'
import type { Json, JsonObject } from './schema'

// `slot` is the formula prefix that reaches the value from another container; null where every container shares the
// values (an item's active and passives) or there is only one (rune, summoner spell).
export interface NamedValue { slot: string | null, name: string, formula: string }

const CHAMPION_SLOTS = ['passive', 'q', 'w', 'e', 'r']
const SINGLE_CONTAINER: Record<string, string> = { rune: 'passive', summonerspell: 'ability' }

export function namedValues(type: string, document: JsonObject | null): NamedValue[] {
  if (!document) return []
  if (type === 'item') return valuesOf(document, null)
  if (type in SINGLE_CONTAINER) return valuesOf(document[SINGLE_CONTAINER[type]!], null)
  // Extra abilities are the slots x1, x2, … in their list order (ActionType).
  const extras = Array.isArray(document.extra_abilities) ? document.extra_abilities : []
  return [
    ...CHAMPION_SLOTS.flatMap(slot => valuesOf(document[slot], slot)),
    ...extras.flatMap((extra, index) => valuesOf(extra, `x${index + 1}`)),
  ]
}

function valuesOf(container: Json | undefined, slot: string | null): NamedValue[] {
  const values = isObject(container) && isObject(container.values) ? container.values : {}
  return Object.entries(values).map(([name, formula]) => ({ slot, name, formula: String(formula) }))
}

// What a formula in the container `from` writes to read the value: bare in its own container, else with the prefix.
// `from` null (a form outside the champion slots) always prefixes, which is right from anywhere.
export const referenceTo = (value: NamedValue, from: string | null): string =>
  value.slot === null || value.slot === from ? value.name : `${value.slot}.${value.name}`

// An identifier that isn't part of a number (`1e5`) or an attribute, optionally with one `prefix.`.
const REFERENCE = /(?<![\w.])([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?/g

export function usedValues(formula: string, values: NamedValue[], from: string | null): NamedValue[] {
  const used = new Set<NamedValue>()
  for (const [, first, second] of formula.matchAll(REFERENCE)) {
    const [slot, name] = second === undefined ? [from, first] : [first, second]
    const value = values.find(candidate => candidate.name === name
      && (candidate.slot === null ? second === undefined : candidate.slot === slot))
    if (value) used.add(value)
  }
  return [...used]
}

// Every buff the document defines, in any container or pet passive: the same set the data checks know.
export function documentBuffs(document: Json | undefined): string[] {
  const names = new Set<string>()
  const walk = (value: Json | undefined): void => {
    if (Array.isArray(value)) return value.forEach(walk)
    if (!isObject(value)) return
    for (const [key, child] of Object.entries(value)) {
      if (key === 'buffs' && Array.isArray(child)) {
        child.forEach(buff => { if (isObject(buff) && typeof buff.name === 'string' && buff.name) names.add(buff.name) })
      }
      walk(child)
    }
  }
  walk(document)
  return [...names].sort()
}

const BY_LEVEL = /by_level\(([^()]*)\)/g
const LONG_DECIMAL = /(?<![\w.])\d+\.\d{5,}/g

// For display only: CDragon's per-level tables have 20 values with 12 decimals each. The hover keeps the full formula.
export function shortFormula(formula: string): string {
  return formula
    .replace(LONG_DECIMAL, number => String(Number(Number(number).toFixed(4))))
    .replace(BY_LEVEL, (whole, args: string) => {
      const values = args.split(',').map(value => value.trim())
      return values.length > 2 ? `by_level(${values[0]} … ${values[values.length - 1]})` : whole
    })
}

export function insertAt(text: string, start: number, end: number, insert: string): { value: string, caret: number } {
  return { value: text.slice(0, start) + insert + text.slice(end), caret: start + insert.length }
}
