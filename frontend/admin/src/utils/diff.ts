import { isObject, labelFor } from './schema'
import type { Json, SchemaNode } from './schema'

export type Path = (string | number)[]
// `undefined` on one side: the entry or key exists only on the other one (added or removed).
export interface Change { path: Path, before: Json | undefined, after: Json | undefined }

export function isEqual(a: Json | undefined, b: Json | undefined): boolean {
  if (a === b) return true
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((item, i) => isEqual(item, b[i]))
  if (isObject(a) && isObject(b)) {
    const keys = Object.keys(a)
    return keys.length === Object.keys(b).length && keys.every(key => key in b && isEqual(a[key], b[key]))
  }
  return false
}

// A field nobody filled in: it holds its schema default, or none where none is allowed. A required field without a
// default always counts as filled (an action's `target`), even if it holds the first option.
export const isUnset = (schema: SchemaNode, value: Json): boolean =>
  schema.default !== undefined ? isEqual(value, schema.default) : Boolean(schema.nullable) && value === null

// Plain JSON copy; also works on Vue's reactive proxies, which structuredClone refuses.
export const clone = <T extends Json>(value: T): T => JSON.parse(JSON.stringify(value))

// The changed leaves. Lists are compared by position, so moving an entry changes both places. An action whose
// type changed is one change, not one per field.
export function changesBetween(before: Json | undefined, after: Json | undefined, path: Path = []): Change[] {
  if (isEqual(before, after)) return []
  if (Array.isArray(before) && Array.isArray(after)) {
    const length = Math.max(before.length, after.length)
    return Array.from({ length }, (_, i) => changesBetween(before[i], after[i], [...path, i])).flat()
  }
  if (isObject(before) && isObject(after) && before.type_ === after.type_) {
    const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])]
    return keys.flatMap(key => changesBetween(before[key], after[key], [...path, key]))
  }
  return [{ path, before, after }]
}

// `Q › Rules #1 › Actions #2 › Props › Amount`: a list index belongs to the list's name.
export const formatPath = (path: Path): string => path
  .reduce<string[]>((parts, part) => typeof part === 'number'
    ? [...parts.slice(0, -1), `${parts[parts.length - 1] ?? ''} #${part + 1}`.trim()]
    : [...parts, labelFor(part)], [])
  .join(' › ')

export function formatValue(value: Json | undefined): string {
  if (value === undefined) return '(none)'
  if (typeof value === 'string') return `"${value}"`
  const compact = JSON.stringify(value)
  return compact.length > 60 ? JSON.stringify(value, null, 2) : compact
}
