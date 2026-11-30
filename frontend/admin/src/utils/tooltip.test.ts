import { describe, expect, it } from 'vitest'

import type { NamedValue } from './named'
import { placeholderValue, tooltipTokens } from './tooltip'

describe('tooltipTokens', () => {
  it('turns tags into marks and placeholders into values', () => {
    expect(tooltipTokens('Deals <magicDamage>@TotalDamage@ magic damage</magicDamage>.')).toEqual([
      { kind: 'text', text: 'Deals ', mark: null },
      { kind: 'value', expression: 'TotalDamage', mark: 'magic' },
      { kind: 'text', text: ' magic damage', mark: 'magic' },
      { kind: 'text', text: '.', mark: null },
    ])
  })

  it('takes the innermost known tag and closes up to the matching one', () => {
    const tokens = tooltipTokens('<attention><font color=\'#FF0000\'>@Range@</font> Range</attention><status>Stun')
    expect(tokens).toEqual([
      { kind: 'value', expression: 'Range', mark: 'keyword' },
      { kind: 'text', text: ' Range', mark: 'keyword' },
      { kind: 'text', text: 'Stun', mark: 'status' },
    ])
  })

  it('breaks lines and drops the breaks of empty sections', () => {
    const tokens = tooltipTokens('<section></section><section><mainText>A<br><br><br>B<li>C</li></mainText></section><section></section>')
    expect(tokens.map(token => token.kind === 'break' ? '|' : 'text' in token ? token.text : '')).toEqual(
      ['A', '|', '|', 'B', '|', '• ', 'C'])
  })

  it('drops icons, keeps unresolved string table keys and decodes entities', () => {
    expect(tooltipTokens('%i:scaleAD% {{ Item_Cooldown }}&nbsp;s')).toEqual([
      { kind: 'text', text: ' ', mark: null },
      { kind: 'unresolved', text: '{{ Item_Cooldown }}' },
      { kind: 'text', text: ' s', mark: null },
    ])
  })
})

describe('placeholderValue', () => {
  const values: NamedValue[] = [
    { slot: 'q', name: 'TotalDamage', formula: '10' },
    { slot: 'w', name: 'Duration', formula: '2' },
    { slot: 'w', name: 'TotalDamage', formula: '20' },
  ]

  it('finds the container\'s own value, also behind a multiplier or in another case', () => {
    expect(placeholderValue('TotalDamage*100', values, 'q')?.formula).toBe('10')
    expect(placeholderValue('totaldamage', values, 'w')?.formula).toBe('20')
  })

  it('finds another spell\'s value only for a spell reference', () => {
    expect(placeholderValue('Spell.SonaW:Duration', values, 'q')?.slot).toBe('w')
    expect(placeholderValue('Duration', values, 'q')).toBeUndefined()
  })
})
