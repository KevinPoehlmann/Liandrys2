import type { EditorTab } from './editorTypes'

export interface PatchChange { source: string, text: string, details?: string[], hotfix?: string | null }
export interface PatchChanges { patch: string, changes: PatchChange[] }
// GET /admin/<type>/{id}/history: a slot whose previous patch is unvalidated, with the changes of every patch since
// its last validated version (oldest first, ending with the edited patch).
export interface SlotHistory { slot: string, name: string, patches: PatchChanges[] }

// Champions are validated per ability (extra abilities by key), the other types as a whole ("document").
export function historyFor(histories: SlotHistory[], tab: EditorTab): SlotHistory | undefined {
  if (tab.field === null) return undefined
  const slot = tab.entryKey ?? tab.id
  return histories.find(history => history.slot === slot) ?? histories.find(history => history.slot === 'document')
}

// The edited patch's own changes are already shown with its texts.
export const earlierPatches = (history: SlotHistory): PatchChanges[] => history.patches.slice(0, -1)
