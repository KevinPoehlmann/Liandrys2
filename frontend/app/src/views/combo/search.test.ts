import { describe, expect, it } from 'vitest'
import { search } from './search'

const champions = [
  { name: "Kai'Sa", id: 'Kaisa' },
  { name: 'Nunu & Willump', id: 'Nunu' },
  { name: 'Wukong', id: 'MonkeyKing' },
  { name: 'Shaco', id: 'Shaco' },
  { name: 'Sona', id: 'Sona' }
]
const names = (query: string) => search(champions, query, c => [c.name, c.id]).map(c => c.name)

describe('search', () => {
  it('ignores case, accents, spaces and punctuation', () => {
    expect(names('KAISA')).toEqual(["Kai'Sa"])
    expect(names('nunu&w')).toEqual(['Nunu & Willump'])
  })

  it('also finds the id', () => {
    expect(names('monkey')).toEqual(['Wukong'])
  })

  it('puts the names starting with the query first', () => {
    expect(names('s')).toEqual(['Shaco', 'Sona', "Kai'Sa"])
  })

  it('keeps everything for an empty query', () => {
    expect(names(' ')).toHaveLength(champions.length)
  })
})
