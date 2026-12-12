// The client's two filter rows above the champion grid: one position and one class at most, like in champion select.

export const POSITIONS = ['top', 'jungle', 'mid', 'bot', 'support'] as const
export const CLASSES = ['Assassin', 'Fighter', 'Mage', 'Marksman', 'Support', 'Tank'] as const
export type Position = typeof POSITIONS[number]
export type ChampionClass = typeof CLASSES[number]

export interface ChampionFilter {
  position: Position | null
  championClass: ChampionClass | null
}

export const POSITION_LABELS: Record<Position, string> = { top: 'Top', jungle: 'Jungle', mid: 'Middle', bot: 'Bottom', support: 'Support' }

const iconsIn = (files: Record<string, string>) =>
  Object.fromEntries(Object.entries(files).map(([path, url]) => [path.split('/').pop()!.replace(/\.\w+$/, ''), url]))
export const POSITION_ICONS: Record<string, string> =
  iconsIn(import.meta.glob<string>('../../assets/positions/*.svg', { eager: true, import: 'default' }))
export const CLASS_ICONS: Record<string, string> =
  iconsIn(import.meta.glob<string>('../../assets/classes/*.png', { eager: true, import: 'default' }))

/** Clicking the chosen icon again clears the row. */
export const toggled = <T>(current: T | null, clicked: T): T | null => current === clicked ? null : clicked

export function matchesFilter(champion: { positions: Position[]; classes: ChampionClass[] }, filter: ChampionFilter): boolean {
  return (!filter.position || champion.positions.includes(filter.position))
    && (!filter.championClass || champion.classes.includes(filter.championClass))
}
