import { describe, expect, it } from 'vitest'
import { iconFile, lookOf } from './tooltips'

describe('tooltip looks', () => {
  it('colors damage like the chart and leaves unknown tags plain', () => {
    expect([lookOf('magicDamage'), lookOf('physicalDamage'), lookOf('trueDamage')]).toEqual(['magic', 'physical', 'true'])
    expect([lookOf('lol-uikit-tooltipped-keyword'), lookOf(null)]).toEqual([null, null])
  })

  it('shows the stat icons it has a file for', () => {
    expect([iconFile('scaleAP'), iconFile('scaleCooldown'), iconFile('activeEffect')]).toEqual(['ap', 'haste', null])
  })
})
