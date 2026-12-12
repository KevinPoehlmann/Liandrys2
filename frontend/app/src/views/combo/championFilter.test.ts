import { describe, expect, it } from 'vitest'
import { type ChampionClass, type Position, CLASSES, CLASS_ICONS, POSITIONS, POSITION_ICONS, matchesFilter, toggled } from './championFilter'

const annie = { positions: ['mid', 'support'] as Position[], classes: ['Mage', 'Support'] as ChampionClass[] }

describe('matchesFilter', () => {
  it('lets everything through without a choice', () => {
    expect(matchesFilter(annie, { position: null, championClass: null })).toBe(true)
  })

  it('matches any of the champion\'s positions and classes, not only the main one', () => {
    expect(matchesFilter(annie, { position: 'support', championClass: null })).toBe(true)
    expect(matchesFilter(annie, { position: null, championClass: 'Support' })).toBe(true)
  })

  it('needs both rows to match', () => {
    expect(matchesFilter(annie, { position: 'mid', championClass: 'Tank' })).toBe(false)
    expect(matchesFilter(annie, { position: 'top', championClass: 'Mage' })).toBe(false)
  })
})

describe('toggled', () => {
  it('picks a new icon and clears the chosen one', () => {
    expect(toggled<Position>('mid', 'top')).toBe('top')
    expect(toggled<Position>('mid', 'mid')).toBe(null)
  })
})

describe('icons', () => {
  it('exist for every position and class', () => {
    expect(POSITIONS.filter(position => !POSITION_ICONS[position])).toEqual([])
    expect(CLASSES.filter(championClass => !CLASS_ICONS[championClass.toLowerCase()])).toEqual([])
  })
})
