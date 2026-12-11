import type { ActionType, ScenarioInput } from './api'

// The controls for scenario and per-cast inputs. The state keeps only values that differ from the default, so a
// reset is a delete and an untouched input follows its default when the data changes.

export type InputValue = number | number[]
export type InputValues = Record<string, InputValue>
export type InputControl = 'choice' | 'toggle' | 'number'

/** A yes/no input has no own flag in the data: a whole 0–1 range with a default of 0 or 1 is read as one. */
export function controlOf(input: ScenarioInput): InputControl {
  if (input.choices.length) return 'choice'
  const yesNo = input.min === 0 && input.max === 1 && (input.default === 0 || input.default === 1)
  return yesNo && !input.many ? 'toggle' : 'number'
}

export const scenarioInputs = (inputs: ScenarioInput[]) => inputs.filter(i => !i.per_cast)

// A per-cast list would need a list in `params`, which takes single numbers.
export const castInputs = (inputs: ScenarioInput[], slot: ActionType) =>
  inputs.filter(i => i.per_cast && !i.many && i.slot === slot)

/** Whole numbers step by 1; anything else (a charge time) by hundredths. */
export function stepOf(input: ScenarioInput): number {
  const numbers = [input.min, input.max, ...[input.default].flat()].filter((n): n is number => n !== null)
  return numbers.every(Number.isInteger) ? 1 : 0.01
}

export function clampValue(input: ScenarioInput, value: number): number {
  if (input.choices.length) return Math.min(input.choices.length - 1, Math.max(0, Math.round(value)))
  return Math.min(input.max ?? Infinity, Math.max(input.min ?? -Infinity, value))
}

export const valueOf = (values: InputValues, input: ScenarioInput): InputValue => values[input.name] ?? input.default

const sameValue = (a: InputValue, b: InputValue) => JSON.stringify(a) === JSON.stringify(b)

/** Sets a value in place; the default removes it. */
export function setValue(values: InputValues, input: ScenarioInput, value: InputValue): void {
  const fitted = Array.isArray(value) ? value.map(v => clampValue(input, v)) : clampValue(input, value)
  if (sameValue(fitted, input.default)) delete values[input.name]
  else values[input.name] = fitted
}

/** The values the build still has, clamped to its bounds. The setup tolerates stale values, the simulation refuses
 * them, so the UI fits its state to every new setup answer. */
export function fitValues(values: InputValues, inputs: ScenarioInput[]): InputValues {
  const fitted: InputValues = {}
  for (const input of inputs) {
    const value = values[input.name]
    if (value === undefined || Array.isArray(value) !== input.many) continue
    setValue(fitted, input, value)
  }
  return fitted
}
