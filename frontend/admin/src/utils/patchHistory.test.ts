import { describe, expect, it } from 'vitest'

import { EDITOR_TYPES } from './editorTypes'
import { earlierPatches, historyFor } from './patchHistory'
import type { SlotHistory } from './patchHistory'

const patches = [{ patch: '16.22.1', changes: [] }, { patch: '16.23.1', changes: [] }]
const history = (slot: string): SlotHistory => ({ slot, name: slot, patches })

describe('patch history', () => {
  it('belongs to a champion tab by slot, an extra ability by key', () => {
    const tabs = EDITOR_TYPES.champion!.tabs({ passive: {}, q: {}, w: {}, e: {}, r: {},
                                               extra_abilities: [{ key: 'takedown' }] })
    const histories = [history('q'), history('takedown')]
    expect(tabs.map(tab => historyFor(histories, tab)?.slot))
      .toEqual([undefined, undefined, 'q', undefined, undefined, undefined, 'takedown'])
  })

  it('belongs to every tab of a type validated as a whole', () => {
    const tabs = EDITOR_TYPES.item!.tabs({ active: null, passives: [] })
    expect(tabs.map(tab => historyFor([history('document')], tab)?.slot)).toEqual(
      tabs.map(tab => tab.field === null ? undefined : 'document'))
  })

  it('leaves out the edited patch, whose changes show with its texts', () => {
    expect(earlierPatches(history('q')).map(entry => entry.patch)).toEqual(['16.22.1'])
  })
})
