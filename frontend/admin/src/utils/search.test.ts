import { describe, expect, it } from 'vitest'

import { matchesSearch } from './search'

describe('matchesSearch', () => {
  it('matches every name for an empty query', () => {
    expect(matchesSearch('Ahri', '')).toBe(true)
    expect(matchesSearch('Ahri', '  ')).toBe(true)
  })

  it('ignores case, apostrophes, spaces and accents', () => {
    expect(matchesSearch("Kai'Sa", 'kaisa')).toBe(true)
    expect(matchesSearch("Liandry's Torment", 'liandrys tor')).toBe(true)
    expect(matchesSearch('Nunu & Willump', 'nunuwill')).toBe(true)
    expect(matchesSearch('Pokémon', 'pokemon')).toBe(true)
  })

  it('matches anywhere in the name', () => {
    expect(matchesSearch("Zhonya's Hourglass", 'hourglass')).toBe(true)
    expect(matchesSearch('Ignite', 'flash')).toBe(false)
  })
})
