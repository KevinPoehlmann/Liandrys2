import { describe, expect, it } from 'vitest'

import { choiceLabel, keyProblem, newExtraAbility, suggestedKey, unusedChoices, withoutExtra } from './extraAbility'
import type { JsonObject } from './schema'

const q2 = { full: 'nidalee_q2.png', group: 'spell' }
const rImage = { full: 'AspectOfTheCougar.png', group: 'spell' }
const takedown = { key: 'takedown', spell: 'Takedown', name: 'Takedown / Javelin Toss' }
const champion: JsonObject = {
  r: { maxrank: 4, image: rImage }, icons: { nidalee_q2: q2 }, extra_abilities: [takedown],
}
const blank: JsonObject = { name: '', key: '', rank_from: 'q', maxrank: 0, image: { full: '', group: '' },
  icon: null, spell: null, cost: '0', cooldown: '0', rules: [] }
const swipe = { spell: 'Swipe', name: 'Swipe / Primal Surge', icon: 'nidalee_e2' }

describe('extra abilities', () => {
  it('suggests the own part of a form’s name as key', () => {
    expect(suggestedKey('Takedown / Javelin Toss')).toBe('takedown')
    expect(suggestedKey('Subject: Disaster')).toBe('subject_disaster')
  })

  it('rejects keys that are empty, taken or a slot', () => {
    expect(keyProblem(champion, 'swipe')).toBeNull()
    expect(keyProblem(champion, 'takedown')).toContain('taken')
    expect(keyProblem(champion, 'r')).toContain('slot')
    expect(keyProblem(champion, '')).not.toBeNull()
    expect(keyProblem(champion, 'Swipe')).not.toBeNull()
  })

  it('offers only spells no extra ability uses yet', () => {
    const choices = [{ spell: 'Takedown', name: 'Takedown', icon: null }, swipe]
    expect(unusedChoices(choices, champion)).toEqual([swipe])
  })

  it('builds a new extra ability from a spell', () => {
    const takedownChoice = { spell: 'Takedown', name: 'Takedown / Javelin Toss', icon: 'nidalee_q2' }
    const extra = newExtraAbility(blank, champion, { key: 'new', name: '', rankFrom: 'r', maxrank: 4, choice: takedownChoice })
    expect(extra).toMatchObject({ name: 'Takedown / Javelin Toss', key: 'new', rank_from: 'r', maxrank: 4,
      icon: 'nidalee_q2', spell: 'Takedown', image: q2, cost: 'mana', cooldown: 'cooldownTime', rules: [] })
  })

  it('falls back to the rank slot’s image and the key as name without a spell', () => {
    const extra = newExtraAbility(blank, champion, { key: 'hijack', name: '', rankFrom: 'r', maxrank: 3, choice: null })
    expect(extra).toMatchObject({ name: 'hijack', spell: null, icon: null, image: rImage, cost: '0' })
  })

  it('takes the typed name for a spell without one', () => {
    const severum = { spell: 'ApheliosSeverumQ', name: '', icon: null }
    const extra = newExtraAbility(blank, champion, { key: 'severum', name: 'Severum', rankFrom: 'q', maxrank: 1, choice: severum })
    expect(extra).toMatchObject({ name: 'Severum', spell: 'ApheliosSeverumQ' })
    expect(choiceLabel(severum)).toBe('ApheliosSeverumQ (no name)')
  })

  it('removes an extra ability by its key', () => {
    expect(withoutExtra(champion, 'takedown').extra_abilities).toEqual([])
    expect(champion.extra_abilities).toEqual([takedown])
  })
})
