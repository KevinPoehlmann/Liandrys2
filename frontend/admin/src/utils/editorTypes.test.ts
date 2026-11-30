import { describe, expect, it } from 'vitest'

import { containersOf, EDITOR_TYPES, tabValue, withTabValue } from './editorTypes'
import type { JsonObject } from './schema'

const q = { validated: false }
const takedown = { key: 'takedown', name: 'Takedown', validated: true }
const pounce = { key: 'pounce', name: '', validated: false }
const champion: JsonObject = {
  name: 'Nidalee', passive: { validated: true }, q, w: {}, e: {}, r: {}, extra_abilities: [takedown, pounce],
}
const championTabs = EDITOR_TYPES.champion!.tabs(champion)

describe('editor tabs', () => {
  it('gives a champion a stats tab, its slots and one tab per extra ability', () => {
    expect(championTabs.map(tab => tab.label)).toEqual(['Stats', 'Passive', 'Q', 'W', 'E', 'R', 'Takedown', 'pounce'])
    expect(championTabs[2]).toMatchObject({ field: 'q', slot: 'q', raw: ['q'], texts: q })
    expect(championTabs[7]).toMatchObject(
      { id: 'extra-pounce', field: 'extra_abilities', entryKey: 'pounce', slot: 'x2', raw: ['pounce'] })
  })

  it('reads and replaces the value a tab edits', () => {
    const pounceTab = championTabs[7]!
    expect(tabValue(champion, pounceTab)).toBe(pounce)
    expect(tabValue(champion, championTabs[0]!)).toBeUndefined()
    const changed = withTabValue(champion, pounceTab, { key: 'pounce', name: 'Pounce' })
    expect(changed.extra_abilities).toEqual([takedown, { key: 'pounce', name: 'Pounce' }])
    expect(pounce.name).toBe('')
  })

  it('finds an extra ability by its key, so removing another one shifts nothing', () => {
    const pounceTab = championTabs[7]!
    expect(tabValue({ ...champion, extra_abilities: [pounce] }, pounceTab)).toBe(pounce)
    expect(tabValue({ ...champion, extra_abilities: [takedown] }, pounceTab)).toBeUndefined()
  })

  it('collects the containers behind the tabs, list entries included', () => {
    expect(containersOf(champion, championTabs)).toHaveLength(7)
    const item: JsonObject = { active: null, passives: [{ validated: true }, { validated: false }] }
    expect(containersOf(item, EDITOR_TYPES.item!.tabs(item))).toEqual(item.passives)
  })
})
