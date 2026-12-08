import { describe, expect, it } from 'vitest'

import { crumbOf, defaultFor, kindOf, labelFor, matchingOption, resolve, summaryOf } from './schema'
import type { RootSchema, SchemaNode } from './schema'

// The shapes Pydantic 1 writes, as in `GET /admin/champion/schema`.
const root: RootSchema = {
  definitions: {
    Target: { title: 'Target', description: 'An enumeration.', enum: ['enemy', 'owner'], type: 'string' },
    DamageSubType: { title: 'DamageSubType', enum: ['Physical', 'Magic'], type: 'string' },
    DamageProps: {
      type: 'object',
      properties: {
        target: { $ref: '#/definitions/Target' },
        amount: { type: 'string' },
        dmg_sub_type: { default: 'Physical', allOf: [{ $ref: '#/definitions/DamageSubType' }] },
      },
    },
    DamageAction: {
      type: 'object',
      properties: { type_: { enum: ['Damage'], type: 'string' }, props: { $ref: '#/definitions/DamageProps' } },
    },
    HealAction: {
      type: 'object',
      properties: { type_: { enum: ['Heal'], type: 'string' }, props: { type: 'object', properties: {} } },
    },
  },
}
const action: SchemaNode = {
  discriminator: { propertyName: 'type_', mapping: { Damage: '#/definitions/DamageAction', Heal: '#/definitions/HealAction' } },
  oneOf: [{ $ref: '#/definitions/DamageAction' }, { $ref: '#/definitions/HealAction' }],
}
const inputDefault: SchemaNode = { default: 0, anyOf: [{ type: 'number' }, { type: 'array', items: { type: 'number' } }] }

describe('resolve', () => {
  it('follows a $ref and keeps the field’s own hints', () => {
    const schema = resolve({ $ref: '#/definitions/Target', nullable: true }, root)
    expect(schema.enum).toEqual(['enemy', 'owner'])
    expect(schema.nullable).toBe(true)
  })

  it('unwraps the allOf Pydantic puts around a field with a default', () => {
    const schema = resolve({ default: 'Magic', allOf: [{ $ref: '#/definitions/DamageSubType' }] }, root)
    expect(schema).toMatchObject({ enum: ['Physical', 'Magic'], default: 'Magic' })
    expect(schema.allOf).toBeUndefined()
  })

  it('fails on an unknown definition', () => {
    expect(() => resolve({ $ref: '#/definitions/Missing' }, root)).toThrow('Missing')
  })
})

describe('kindOf', () => {
  it.each<[SchemaNode, string]>([
    [action, 'union'],
    [inputDefault, 'choice'],
    [{ enum: ['Damage'] }, 'constant'],
    [{ enum: ['a', 'b'] }, 'enum'],
    [{ type: 'integer' }, 'integer'],
    [{ type: 'string' }, 'string'],
    [{ type: 'string', format: 'formula' }, 'formula'],
    [{ type: 'string', format: 'buff' }, 'buff'],
    [{ type: 'string', format: 'spell' }, 'spell'],
    [{ type: 'string', format: 'icon' }, 'icon'],
    [{ type: 'string', format: 'missile' }, 'missile'],
    [{ type: 'string', format: 'date-time' }, 'string'],
    [{ type: 'array', items: { type: 'string' } }, 'list'],
    [{ type: 'object', properties: {} }, 'object'],
    [{ type: 'object', additionalProperties: { type: 'string' } }, 'dict'],
    [{}, 'unknown'],
  ])('%j is %s', (schema, kind) => {
    expect(kindOf(schema)).toBe(kind)
  })
})

describe('defaultFor', () => {
  it('builds a new action of the first type, with every field', () => {
    expect(defaultFor(action, root)).toEqual({
      type_: 'Damage',
      props: { target: 'enemy', amount: '', dmg_sub_type: 'Physical' },
    })
  })

  it('starts a nullable field without a default as none', () => {
    expect(defaultFor({ $ref: '#/definitions/Target', nullable: true }, root)).toBeNull()
  })

  it('copies the default, so new entries don’t share it', () => {
    const node: SchemaNode = { type: 'array', default: ['Ability damage'] }
    const value = defaultFor(node, root)
    expect(value).toEqual(['Ability damage'])
    expect(value).not.toBe(node.default)
  })

  it('starts a number at its minimum', () => {
    expect(defaultFor({ type: 'integer', minimum: 1 }, root)).toBe(1)
  })

  it('starts a number inside its exclusive bounds', () => {
    expect(defaultFor({ type: 'number', exclusiveMinimum: 0, exclusiveMaximum: 1 }, root)).toBe(0.5)
    expect(defaultFor({ type: 'number', exclusiveMinimum: 0 }, root)).toBe(1)
    expect(defaultFor({ type: 'integer', exclusiveMinimum: 0, exclusiveMaximum: 10 }, root)).toBe(1)
  })
})

describe('matchingOption', () => {
  it('picks the option that fits the value’s type', () => {
    expect(matchingOption(inputDefault.anyOf!, 3, root)).toBe(0)
    expect(matchingOption(inputDefault.anyOf!, [1, 2, 3], root)).toBe(1)
  })
})

describe('labels', () => {
  it('turns field names into labels', () => {
    expect(labelFor('cooldown_starts_after')).toBe('Cooldown starts after')
    expect(labelFor('type_')).toBe('Type')
  })

  it('summarizes a list entry by what it is', () => {
    expect(summaryOf({ type_: 'Damage', props: {} })).toBe('Damage')
    expect(summaryOf({ name: 'Pyromania' })).toBe('Pyromania')
    expect(summaryOf('plain')).toBe('')
  })

  it('summarizes a rule in one line', () => {
    const rule = { trigger: 'on_hit', conditions: [{}], actions: [{ type_: 'Damage' }, { type_: 'ApplyBuff' }] }
    expect(summaryOf(rule)).toBe('on_hit · 1 condition → Damage, ApplyBuff')
    expect(summaryOf({ trigger: null, outcome: 'hit', conditions: [], actions: [] })).toBe('stage [hit] → no actions')
  })

  it('names a list entry briefly for the breadcrumb', () => {
    expect(crumbOf({ trigger: 'on_hit', conditions: [{}], actions: [{ type_: 'Damage' }] }, 1)).toBe('#2 on_hit')
    expect(crumbOf({ trigger: null, actions: [] }, 0)).toBe('#1 stage')
    expect(crumbOf({ type_: 'Damage', props: {} }, 0)).toBe('#1 Damage')
    expect(crumbOf({ amount: '1' }, 2)).toBe('#3')
  })
})
