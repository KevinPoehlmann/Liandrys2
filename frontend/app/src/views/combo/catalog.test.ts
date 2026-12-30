import { describe, expect, it } from 'vitest'
import type { Origin } from './api'
import { type PatchData, originInfo } from './catalog'
import { emptyBuild } from './variant'

const entry = (name: string) => ({ name, image: { full: `${name}.png`, group: 'g' } })
const data = {
  champions: [{ champion_id: 'Lux', passive: entry('Illumination'), r: entry('Final Spark') }],
  items: [{ ...entry('Sheen'), item_id: '1' }, { ...entry('Sheen'), item_id: '2', image: { full: 'second.png', group: 'g' } }],
  runes: [entry('Electrocute')], summonerspells: [entry('Ignite')], runeTrees: {}
} as unknown as PatchData
const lux = { ...emptyBuild(), championId: 'Lux', items: ['2'] }
const origin = (kind: Origin['kind'], name: string): Origin => ({ kind, name, buff: null })

describe('originInfo', () => {
  it('finds the champion’s abilities by their slot', () => {
    expect(originInfo(origin('ability', 'R'), lux, data)).toEqual({ name: 'Final Spark (R)', icon: 'images/g/Final Spark.png' })
    expect(originInfo(origin('passive', 'passive'), lux, data)?.name).toBe('Illumination (passive)')
  })

  it('finds runes and summoner spells by name, an item preferably in the build', () => {
    expect(originInfo(origin('rune', 'Electrocute'), lux, data)?.icon).toBe('images/g/Electrocute.png')
    expect(originInfo(origin('summoner', 'Ignite'), lux, data)?.icon).toBe('images/g/Ignite.png')
    expect(originInfo(origin('item', 'Sheen'), lux, data)?.icon).toBe('images/g/second.png')
  })

  it('has nothing for what the patch or the side lacks', () => {
    expect(originInfo(origin('ability', 'R'), emptyBuild(), data)).toBeNull()
    expect(originInfo(origin('item', 'Gone'), lux, data)).toBeNull()
  })
})
