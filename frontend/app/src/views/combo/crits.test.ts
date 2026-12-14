import { describe, expect, it } from 'vitest'
import { critCountOdds, critForNewAttack, critNote, luckModifier, picksByExpectation, setCrit } from './crits'

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)

describe('luckModifier', () => {
  it('is 0 without crit chance and 1 at full crit chance', () => {
    expect(luckModifier(0)).toBe(0)
    expect(luckModifier(1)).toBe(1)
    expect(luckModifier(1.4)).toBe(1)
  })

  it('grows with the crit chance and comes close to the wiki at 63 %', () => {
    expect(luckModifier(0.25)).toBeLessThan(luckModifier(0.5))
    expect(luckModifier(0.63)).toBeCloseTo(0.46, 2)
  })

  it('is defined every 0.5 %, rounding the chance down', () => {
    expect(luckModifier(0.254)).toBe(luckModifier(0.25))
    expect(luckModifier(0.255)).not.toBe(luckModifier(0.25))
  })
})

describe('critCountOdds', () => {
  it('adds up to 1', () => {
    expect(sum(critCountOdds([0.25, 0.25, 0.6, 0.6]))).toBeCloseTo(1, 10)
  })

  it('never crits at 0 % and always at 100 %', () => {
    expect(critCountOdds([0, 0, 0])).toEqual([1, 0, 0, 0])
    expect(critCountOdds([1, 1])).toEqual([0, 0, 1])
  })

  it('starts fresh: the first attack crits with the luck modifier alone', () => {
    const [none, one] = critCountOdds([0.25])
    expect(one).toBeCloseTo(luckModifier(0.25), 10)
    expect(none).toBeCloseTo(1 - luckModifier(0.25), 10)
  })

  it('crits as often as the crit chance over many attacks', () => {
    const odds = critCountOdds(Array(400).fill(0.25))
    const expectedCrits = sum(odds.map((p, crits) => p * crits))
    expect(expectedCrits / 400).toBeCloseTo(0.25, 2)
  })

  it('is less streaky than independent rolls', () => {
    // Independent rolls at 50 %: 2 of 2 crits = 25 %. The pseudo-random streak makes a double crit rarer.
    expect(critCountOdds([0.5, 0.5])[2]).toBeLessThan(0.25)
  })
})

describe('critNote', () => {
  it('gives the odds of the picked number of crits', () => {
    const note = critNote([true, false, true], [0.5, 0.5, 0.5])
    expect(note).toEqual({ kind: 'odds', crits: 2, attacks: 3, probability: critCountOdds([0.5, 0.5, 0.5])[2] })
  })

  it('gives none for the expected value', () => {
    expect(critNote([null, null], [0.5, 0.5])).toEqual({ kind: 'expected' })
  })

  it('has no limit on the number of attacks', () => {
    expect(critNote(Array(12).fill(false), Array(12).fill(0.25))).toMatchObject({ kind: 'odds', attacks: 12 })
  })
})

describe('picksByExpectation', () => {
  it('crits the expected number of times, rounded and spread evenly', () => {
    expect(picksByExpectation(Array(8).fill(0.25), [])).toEqual([false, true, false, false, false, true, false, false])
    expect(picksByExpectation(Array(4).fill(0.45), [])).toEqual([false, true, false, true])
    expect(picksByExpectation([0, 0], [])).toEqual([false, false])
    expect(picksByExpectation([1, 1], [])).toEqual([true, true])
  })

  it('counts fixed picks as they are', () => {
    expect(picksByExpectation(Array(4).fill(0.5), [true, null, null, null])).toEqual([true, false, true, false])
  })
})

type TestAction = { id: number; slot: 'ba' | 'q'; crit: boolean | null }
const lanesOf = (blue: TestAction[], red: TestAction[] = []) => ({ blue, red })
const attack = (id: number, crit: boolean | null = null): TestAction => ({ id, slot: 'ba', crit })
const quarter = () => 0.25

describe('setCrit', () => {
  it('picks the whole combo by expectation when one attack leaves the expected value', () => {
    const blue = [attack(1), { id: 2, slot: 'q' as const, crit: null }, attack(3), attack(4), attack(5)]
    const red = [attack(6), attack(7)]
    const lanes = lanesOf(blue, red)

    setCrit(lanes, blue[0], true, quarter)

    expect(blue.map(a => a.crit)).toEqual([true, null, false, false, false])
    expect(red.map(a => a.crit)).toEqual([false, true])
  })

  it('changes only that attack while the combo is picked', () => {
    const lanes = lanesOf([attack(1, false), attack(2, false)], [attack(3, true)])

    setCrit(lanes, lanes.blue[1], true, quarter)

    expect([...lanes.blue, ...lanes.red].map(a => a.crit)).toEqual([false, true, true])
  })

  it('takes the whole combo back to the expected value', () => {
    const lanes = lanesOf([attack(1, true), attack(2, false)], [attack(3, true)])

    setCrit(lanes, lanes.red[0], null, quarter)

    expect([...lanes.blue, ...lanes.red].map(a => a.crit)).toEqual([null, null, null])
  })
})

describe('critForNewAttack', () => {
  it('uses the expected value while the combo does', () => {
    expect(critForNewAttack(lanesOf([attack(1)]), 'blue', quarter, 0.25)).toBeNull()
  })

  it('continues the lane by expectation while the combo is picked', () => {
    expect(critForNewAttack(lanesOf([attack(1, false)]), 'blue', quarter, 0.25)).toBe(true)
    expect(critForNewAttack(lanesOf([attack(1, false), attack(2, true)]), 'blue', quarter, 0.25)).toBe(false)
    expect(critForNewAttack(lanesOf([], [attack(1, true)]), 'blue', quarter, 0.25)).toBe(false)
  })
})
