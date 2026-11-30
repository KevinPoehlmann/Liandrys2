import { describe, expect, it } from 'vitest'

import { containersOf, EDITOR_TYPES, tabValue, withTabValue } from './editorTypes'
import type { JsonObject } from './schema'

const q = { validated: false }
const takedown = { key: 'Takedown', name: 'Takedown', validated: true }
const pounce = { key: 'Pounce', name: '', validated: false }
const champion: JsonObject = {
  name: 'Nidalee', passive: { validated: true }, q, w: {}, e: {}, r: {}, extra_abilities: [takedown, pounce],
}
const championTabs = EDITOR_TYPES.champion!.tabs(champion)

describe('editor tabs', () => {
  it('gives a champion a stats tab, its slots and one tab per extra ability', () => {
    expect(championTabs.map(tab => tab.label)).toEqual(['Stats', 'Passive', 'Q', 'W', 'E', 'R', 'Takedown', 'Pounce'])
    expect(championTabs[2]).toMatchObject({ field: 'q', slot: 'q', raw: ['q'], texts: q })
    expect(championTabs[7]).toMatchObject({ id: 'x2', field: 'extra_abilities', index: 1, slot: null, raw: [] })
  })

  it('reads and replaces the value a tab edits', () => {
    const pounceTab = championTabs[7]!
    expect(tabValue(champion, pounceTab)).toBe(pounce)
    expect(tabValue(champion, championTabs[0]!)).toBeUndefined()
    const changed = withTabValue(champion, pounceTab, { key: 'Pounce', name: 'Pounce' })
    expect(changed.extra_abilities).toEqual([takedown, { key: 'Pounce', name: 'Pounce' }])
    expect(pounce.name).toBe('')
  })

  it('collects the containers behind the tabs, list entries included', () => {
    expect(containersOf(champion, championTabs)).toHaveLength(7)
    const item: JsonObject = { active: null, passives: [{ validated: true }, { validated: false }] }
    expect(containersOf(item, EDITOR_TYPES.item!.tabs(item))).toEqual(item.passives)
  })
})
