import { describe, expect, it } from 'vitest'

import { changesBetween, clone, formatPath, formatValue, isEqual, isUnset } from './diff'

describe('isUnset', () => {
  it('is unset at its default', () => {
    expect(isUnset({ type: 'string', default: '0' }, '0')).toBe(true)
    expect(isUnset({ type: 'array', default: [] }, [])).toBe(true)
    expect(isUnset({ type: 'string', default: '0' }, 'delay')).toBe(false)
  })

  it('is unset at none only where none is allowed', () => {
    expect(isUnset({ type: 'string', nullable: true }, null)).toBe(true)
    expect(isUnset({ type: 'string', nullable: true }, 'on_hit')).toBe(false)
  })

  it('counts a required field without a default as filled', () => {
    expect(isUnset({ enum: ['self', 'target'], type: 'string' }, 'self')).toBe(false)
  })
})

const stored = {
  cooldown: '10',
  rules: [{ trigger: 'cast', actions: [{ type_: 'Damage', props: { amount: 'BaseDamage', vamp: 0 } }] }],
}

describe('isEqual', () => {
  it('compares deeply, ignoring key order', () => {
    expect(isEqual({ a: [1, { b: 2 }], c: null }, { c: null, a: [1, { b: 2 }] })).toBe(true)
    expect(isEqual({ a: 1 }, { a: 1, b: 2 })).toBe(false)
    expect(isEqual([1, 2], [2, 1])).toBe(false)
    expect(isEqual(0, null)).toBe(false)
  })
})

describe('changesBetween', () => {
  it('lists each changed leaf with its path', () => {
    const edited = clone(stored)
    edited.rules[0]!.actions[0]!.props.amount = 'BaseDamage + 0.5 * ap'
    edited.cooldown = '8'
    expect(changesBetween(stored, edited)).toEqual([
      { path: ['cooldown'], before: '10', after: '8' },
      { path: ['rules', 0, 'actions', 0, 'props', 'amount'], before: 'BaseDamage', after: 'BaseDamage + 0.5 * ap' },
    ])
  })

  it('reports an action whose type changed as one change', () => {
    const edited = { ...clone(stored), rules: [{ trigger: 'cast', actions: [{ type_: 'Heal', props: { amount: '' } }] }] }
    const changes = changesBetween(stored, edited)
    expect(changes).toHaveLength(1)
    expect(changes[0]!.path).toEqual(['rules', 0, 'actions', 0])
  })

  it('marks added and removed entries with an undefined side', () => {
    expect(changesBetween([1], [1, 2])).toEqual([{ path: [1], before: undefined, after: 2 }])
    expect(changesBetween({ a: 1 }, {})).toEqual([{ path: ['a'], before: 1, after: undefined }])
  })

  it('finds nothing in equal documents', () => {
    expect(changesBetween(stored, clone(stored))).toEqual([])
  })
})

describe('formatting', () => {
  it('writes paths the way the form labels them', () => {
    expect(formatPath(['q', 'rules', 0, 'actions', 1, 'props', 'amount'])).toBe('Q › Rules #1 › Actions #2 › Props › Amount')
    expect(formatPath([2, 'name'])).toBe('#3 › Name')
  })

  it('quotes strings and names what is missing', () => {
    expect(formatValue('10')).toBe('"10"')
    expect(formatValue(undefined)).toBe('(none)')
    expect(formatValue(null)).toBe('null')
  })
})
