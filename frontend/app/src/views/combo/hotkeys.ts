import type { ActionType } from './api'

// Keys that add an action to the active lane, like the game's default keys.
export const HOTKEYS: Record<string, ActionType> = { a: 'ba', q: 'q', w: 'w', e: 'e', r: 'r', d: 's1', f: 's2' }

/** Typing into a field must not add actions. */
export function isTyping(event: KeyboardEvent): boolean {
  const target = event.target as HTMLElement | null
  return !!target && (['INPUT', 'SELECT', 'TEXTAREA'].includes(target.tagName) || target.isContentEditable)
}
