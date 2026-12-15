import type { Side, SimulationResponse } from './api'
import { teamOf } from './api'
import { type Tile, tiles } from './chart'
import { type Line, totalLine } from './contribution'
import type { ChartOptions } from './series'

// Comparing variants: the shown fight is stacked, every other one is a total line; a table lists the tiles of all.

export interface ComparedFight {
  key: string
  name: string
  icon: string | null
  active: boolean
  response: SimulationResponse | null  // null while it runs or when it failed
  error: string | null
}

export interface ComparisonLine {
  key: string
  name: string
  line: Line
  dash: string
}

// The stack uses every series color, so the lines differ by dash and carry their name.
const DASHES = ['8 4', '2 3', '10 3 2 3', '4 4 1 4']

/** Seen from the opponent of the compared side, a line is its fight "vs Aatrox 1". */
export function comparisonLines(fights: ComparedFight[], options: ChartOptions, comparedSide: Side): ComparisonLine[] {
  const prefix = teamOf(options.actor) === comparedSide ? '' : 'vs '
  return fights
    .filter(f => !f.active && f.response)
    .map((f, i) => ({ key: f.key, name: prefix + f.name, line: totalLine(f.response!, options), dash: DASHES[i % DASHES.length] }))
}

export interface ComparisonRow {
  key: string
  name: string
  active: boolean
  tiles: Tile[] | null
  note: string | null  // why there are no tiles
}

export function comparisonRows(fights: ComparedFight[], options: ChartOptions, names: Record<Side, string>): ComparisonRow[] {
  return fights.map(f => ({
    key: f.key,
    name: f.name,
    active: f.active,
    tiles: f.response ? tiles(f.response, options, names) : null,
    note: f.response ? null : f.error ?? 'running…'
  }))
}
