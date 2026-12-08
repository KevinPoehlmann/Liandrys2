// Reads the editor schema of `GET /admin/<type>/schema` (Pydantic's JSON schema plus the hints of
// `ownership.editor_schema`). Pydantic's quirks ($ref, the allOf wrapper) are handled here, not in the components.

// `string` before `boolean` on purpose: Vue turns the union into runtime prop types in this order, and with Boolean
// first it casts an empty string prop to `true` (an emptied input would become `true`).
export type Json = null | string | number | boolean | Json[] | { [key: string]: Json }
export type JsonObject = { [key: string]: Json }

export interface SchemaNode {
  type?: 'string' | 'number' | 'integer' | 'boolean' | 'object' | 'array'
  format?: string  // `formula` or `buff`, from the backend's marked strings (models/rule.py)
  title?: string
  description?: string
  default?: Json
  enum?: string[]
  $ref?: string
  allOf?: SchemaNode[]
  anyOf?: SchemaNode[]
  oneOf?: SchemaNode[]
  discriminator?: { propertyName: string, mapping: Record<string, string> }
  properties?: Record<string, SchemaNode>
  required?: string[]
  additionalProperties?: SchemaNode | boolean
  propertyNames?: { enum: string[] }
  items?: SchemaNode
  nullable?: boolean
  readOnly?: boolean
  minimum?: number
  maximum?: number
  exclusiveMinimum?: number  // Pydantic's gt/lt
  exclusiveMaximum?: number
}

export interface RootSchema extends SchemaNode {
  definitions: Record<string, SchemaNode>
}

export type Kind = 'union' | 'choice' | 'constant' | 'enum' | 'boolean' | 'number' | 'integer' | 'string'
  | 'formula' | 'buff' | 'spell' | 'icon' | 'missile' | 'list' | 'dict' | 'object' | 'unknown'

const STRING_FORMATS: Record<string, Kind> = {
  formula: 'formula', buff: 'buff', spell: 'spell', icon: 'icon', missile: 'missile',
}

const REF_PREFIX = '#/definitions/'
// Pydantic 1 gives every enum this docstring; it says nothing in the form.
const ENUM_DOCSTRING = 'An enumeration.'

// A field's own keys (nullable, readOnly, default) win over the definition it points to.
export function resolve(node: SchemaNode, root: RootSchema): SchemaNode {
  const { $ref, allOf, ...own } = node
  const target = $ref ?? (allOf?.length === 1 ? allOf[0]?.$ref : undefined)
  if (!target) return node
  const definition = root.definitions[target.slice(REF_PREFIX.length)]
  if (!definition) throw new Error(`Unknown schema reference ${target}`)
  return { ...resolve(definition, root), ...own }
}

export function kindOf(schema: SchemaNode): Kind {
  if (schema.oneOf && schema.discriminator) return 'union'
  if (schema.anyOf) return 'choice'
  if (schema.enum) return schema.enum.length === 1 ? 'constant' : 'enum'
  switch (schema.type) {
    case 'string':
      return STRING_FORMATS[schema.format ?? ''] ?? 'string'
    case 'boolean':
    case 'number':
    case 'integer':
      return schema.type
    case 'array':
      return 'list'
    case 'object':
      return schema.properties ? 'object' : typeof schema.additionalProperties === 'object' ? 'dict' : 'unknown'
    default:
      return 'unknown'
  }
}

// A new value for a list entry, a switched action type or a nullable field that is switched on.
export function defaultFor(node: SchemaNode, root: RootSchema): Json {
  const schema = resolve(node, root)
  if (schema.default !== undefined) return structuredClone(schema.default)
  if (schema.nullable) return null
  switch (kindOf(schema)) {
    case 'union':
      return defaultFor(unionVariant(schema, unionTypes(schema)[0]!), root)
    case 'choice':
      return defaultFor(schema.anyOf![0]!, root)
    case 'constant':
    case 'enum':
      return schema.enum![0]!
    case 'boolean':
      return false
    case 'number':
    case 'integer':
      return firstNumber(schema)
    case 'string':
    case 'formula':
    case 'buff':
    case 'spell':
    case 'icon':
    case 'missile':
      return ''
    case 'list':
      return []
    case 'object':
      return Object.fromEntries(Object.entries(schema.properties!).map(([name, field]) => [name, defaultFor(field, root)]))
    default:
      return {}
  }
}

// A start of 0 would fail an exclusive bound (`SlowedWhile.rate`: 0 < rate < 1), so the PUT refused it.
function firstNumber(schema: SchemaNode): number {
  if (schema.minimum !== undefined) return schema.minimum
  const low = schema.exclusiveMinimum
  if (low === undefined) return 0
  const high = schema.exclusiveMaximum ?? schema.maximum
  const step = schema.type === 'integer' || high === undefined ? 1 : Math.min(1, (high - low) / 2)
  return low + step
}

export const unionTypes = (schema: SchemaNode): string[] => Object.keys(schema.discriminator!.mapping)

export const unionVariant = (schema: SchemaNode, type: string): SchemaNode => ({ $ref: schema.discriminator!.mapping[type] })

// For an anyOf without a discriminator (Input.default: a number or a list), the option the value's JSON type fits.
export function matchingOption(options: SchemaNode[], value: Json, root: RootSchema): number {
  const index = options.findIndex(option => fits(resolve(option, root), value))
  return Math.max(index, 0)
}

function fits(schema: SchemaNode, value: Json): boolean {
  if (value === null) return Boolean(schema.nullable)
  if (Array.isArray(value)) return schema.type === 'array'
  if (typeof value === 'number') return schema.type === 'number' || schema.type === 'integer'
  return schema.type === typeof value
}

export const isObject = (value: Json | undefined): value is JsonObject =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export const labelFor = (name: string): string => {
  const words = name.replace(/_+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export const descriptionOf = (schema: SchemaNode): string | undefined =>
  schema.description === ENUM_DOCSTRING ? undefined : schema.description

// A collapsed list entry shows what it is: an action's type, a buff's name, a rule in one line, ...
export function summaryOf(value: Json): string {
  if (!isObject(value)) return ''
  if (Array.isArray(value.actions)) return ruleSummary(value)
  const name = value.type_ ?? value.name ?? value.stat
  return typeof name === 'string' ? name : ''
}

// A list entry in the breadcrumb: kept short, so a rule shows only its trigger.
export function crumbOf(value: Json, index: number): string {
  const name = isObject(value) && Array.isArray(value.actions) ? value.trigger ?? 'stage' : summaryOf(value)
  return name ? `#${index + 1} ${name}` : `#${index + 1}`
}

// `on_hit [crit] · 1 condition → Damage, ApplyBuff`; a rule without a trigger sits in a stage.
function ruleSummary(rule: JsonObject): string {
  const conditions = Array.isArray(rule.conditions) ? rule.conditions.length : 0
  const actions = (rule.actions as Json[]).map(action => isObject(action) ? action.type_ : null)
  return [
    rule.trigger ?? 'stage',
    rule.outcome ? ` [${rule.outcome}]` : '',
    conditions ? ` · ${conditions} condition${conditions === 1 ? '' : 's'}` : '',
    ` → ${actions.filter(Boolean).join(', ') || 'no actions'}`,
  ].join('')
}
