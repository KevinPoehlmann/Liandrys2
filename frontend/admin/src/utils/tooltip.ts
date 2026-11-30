// Riot's tooltips (`tooltip` of a container) as tokens the editor can color: CDragon's tags (`<magicDamage>`,
// `<status>`, …) become marks, `<br>`/`<li>`/`<section>` line breaks, `@Name@` placeholders values.
import type { NamedValue } from './named'

export type Mark = 'magic' | 'physical' | 'true' | 'heal' | 'shield' | 'status' | 'speed' | 'stat' | 'keyword'
  | 'name' | 'note' | 'gold' | 'danger'

export type TooltipToken =
  | { kind: 'text', text: string, mark: Mark | null }
  | { kind: 'value', expression: string, mark: Mark | null }  // `TotalDamage`, `Ratio*100`, `Spell.SonaQ:Duration`
  | { kind: 'unresolved', text: string }  // a string table key the loader didn't replace
  | { kind: 'break' }

const MARK_TAGS: Record<Mark, string[]> = {
  magic: ['magicdamage'],
  physical: ['physicaldamage'],
  true: ['truedamage'],
  heal: ['healing', 'heal', 'health', 'lifesteal', 'omnivamp'],
  shield: ['shield'],
  status: ['status', 'slow', 'keywordstealth'],
  speed: ['speed', 'attackspeed'],
  stat: ['scalead', 'scaleap', 'scalearmor', 'scalemr', 'scalemana', 'scalehealth', 'scalelevel', 'scalelethality',
    'armorpen', 'magicpen', 'statgood', 'level'],
  keyword: ['keywordmajor', 'keyword', 'keywordname', 'attention', 'evolve', 'charge', 'stattracking'],
  name: ['spellname', 'spellpassive', 'spellactive', 'passive', 'passivetext', 'active', 'recast', 'onhit', 'toggle',
    'release', 'unique', 'tap', 'hold', 'raritylegendary', 'raritygeneric', 'b'],
  note: ['rules', 'flavortext', 'specialrules', 'i'],
  gold: ['gold'],
  danger: ['danger'],
}
const MARKS = new Map(Object.entries(MARK_TAGS).flatMap(([mark, tags]) => tags.map(tag => [tag, mark as Mark])))

// How many line breaks an opening tag starts with: a section is a paragraph, a list entry a line.
const BREAKS: Record<string, number> = { br: 1, hr: 1, li: 1, section: 2 }
const ENTITIES: Record<string, string> = { '&nbsp;': ' ', '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" }

// A tag, a placeholder, an icon (`%i:scaleAD%`, dropped) or a string table key (`{{ Item_Cooldown }}`).
const TOKEN = /<(\/?)([a-z][\w-]*)[^>]*>|@([^@]+)@|%i:\w+%|\{\{\s*([^}]*?)\s*\}\}/gi

export function tooltipTokens(tooltip: string): TooltipToken[] {
  const tokens: TooltipToken[] = []
  const open: string[] = []  // tag names, innermost last
  const mark = (): Mark | null => {
    const tag = [...open].reverse().find(name => MARKS.has(name))
    return tag ? MARKS.get(tag)! : null
  }
  const pushText = (text: string) => {
    const decoded = text.replace(/&#?\w+;/g, entity => ENTITIES[entity] ?? entity)
    if (decoded) tokens.push({ kind: 'text', text: decoded, mark: mark() })
  }

  let at = 0
  for (const match of tooltip.matchAll(TOKEN)) {
    pushText(tooltip.slice(at, match.index))
    at = match.index! + match[0].length
    const [, closing, tag, expression, key] = match
    if (tag) {
      const name = tag.toLowerCase()
      if (name in BREAKS) {
        if (closing) continue
        for (let i = 0; i < BREAKS[name]!; i++) tokens.push({ kind: 'break' })
        if (name === 'li') pushText('• ')
      } else if (closing) {
        // Up to the matching opening tag, so one unclosed tag doesn't color the rest of the text.
        const index = open.lastIndexOf(name)
        if (index >= 0) open.length = index
      } else {
        open.push(name)
      }
    } else if (expression !== undefined) {
      tokens.push({ kind: 'value', expression: expression.trim(), mark: mark() })
    } else if (key !== undefined) {
      tokens.push({ kind: 'unresolved', text: `{{ ${key} }}` })
    }
  }
  pushText(tooltip.slice(at))
  return tidyBreaks(tokens)
}

// Empty sections leave runs of breaks: none at the start or end, at most one blank line in between.
function tidyBreaks(tokens: TooltipToken[]): TooltipToken[] {
  const tidy: TooltipToken[] = []
  let breaks = 0
  for (const token of tokens) {
    if (token.kind === 'break') {
      breaks++
      continue
    }
    if (tidy.length) for (let i = 0; i < Math.min(breaks, 2); i++) tidy.push({ kind: 'break' })
    breaks = 0
    tidy.push(token)
  }
  return tidy
}

// The named value a placeholder shows: `@Ratio*100@` is Ratio in percent, `@Spell.SonaQ:Duration@` another spell's
// value. The container's own values first, then (for a reference to another spell) every slot's.
export function placeholderValue(expression: string, values: NamedValue[], from: string | null): NamedValue | undefined {
  const name = expression.split('*')[0]!.split(':').pop()!.trim()
  const own = values.filter(value => value.slot === null || value.slot === from)
  const lower = name.toLowerCase()
  return own.find(value => value.name === name)
    ?? (expression.includes(':') ? values.find(value => value.name === name) : undefined)
    ?? own.find(value => value.name.toLowerCase() === lower)
}
