import { describe, expect, it } from 'vitest'
import type { ScenarioInput } from './api'
import { castInputs, controlOf, fitValues, scenarioInputs, setValue, stepOf } from './inputs'

const input = (name: string, extra: Partial<ScenarioInput> = {}): ScenarioInput => ({
  name, slot: 'passive', origin: { kind: 'passive', name: 'passive', buff: null }, description: '', default: 0,
  min: null, max: null, per_cast: false, many: false, choices: [], ...extra
})

const terrain = input('terrain', { slot: 'e', min: 0, max: 1 })
const pyromania = input('pyromania_start', { default: 4, min: 0, max: 4 })
const form = input('start_form', { choices: ['Human', 'Cougar'] })
const charge = input('tides_charge', { slot: 'e', default: 1, min: 0, max: 1.5, per_cast: true })
const traps = input('traps', { default: [], min: 0, max: 10, many: true })

describe('controlOf', () => {
  it('reads a whole 0-1 range with a 0 or 1 default as yes/no', () => {
    expect(controlOf(terrain)).toBe('toggle')
    expect(controlOf(input('share', { min: 0, max: 1, default: 0.5 }))).toBe('number')
    expect(controlOf(charge)).toBe('number')
  })

  it('shows choices by name', () => {
    expect(controlOf(form)).toBe('choice')
  })
})

describe('stepOf', () => {
  it('steps whole numbers by 1, others by hundredths', () => {
    expect(stepOf(pyromania)).toBe(1)
    expect(stepOf(charge)).toBe(0.01)
  })
})

describe('scenarioInputs and castInputs', () => {
  it('splits the setup inputs from the per-cast inputs of one slot', () => {
    const all = [terrain, pyromania, charge]

    expect(scenarioInputs(all)).toEqual([terrain, pyromania])
    expect(castInputs(all, 'e')).toEqual([charge])
    expect(castInputs(all, 'q')).toEqual([])
  })
})

describe('setValue', () => {
  it('keeps only values that differ from the default', () => {
    const values = { pyromania_start: 2 }

    setValue(values, pyromania, 4)

    expect(values).toEqual({})
  })

  it('clamps to the bounds and to the choices', () => {
    const values = {}

    setValue(values, pyromania, 9)
    setValue(values, form, 3)
    setValue(values, traps, [-1, 4, 12])

    expect(values).toEqual({ start_form: 1, traps: [0, 4, 10] })
  })
})

describe('fitValues', () => {
  it('drops inputs the build no longer has and values of the wrong shape', () => {
    expect(fitValues({ terrain: 1, removed: 3, traps: 2 }, [terrain, traps])).toEqual({ terrain: 1 })
  })

  it('clamps values to bounds that changed with the build', () => {
    expect(fitValues({ pyromania_start: 3 }, [{ ...pyromania, max: 2 }])).toEqual({ pyromania_start: 2 })
  })
})
