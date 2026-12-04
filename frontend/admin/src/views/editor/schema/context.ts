import axios from 'axios'
import { computed, inject, provide, shallowRef } from 'vue'
import type { ComputedRef, InjectionKey, Ref, ShallowRef } from 'vue'

import type { SpellChoice } from '@/utils/extraAbility'
import { missileChoices } from '@/utils/missile'
import type { MissileChoice } from '@/utils/missile'
import { documentBuffs, namedValues } from '@/utils/named'
import type { NamedValue } from '@/utils/named'
import { isObject } from '@/utils/schema'
import type { JsonObject, RootSchema } from '@/utils/schema'

const ROOT: InjectionKey<RootSchema> = Symbol('schema root')
// One request per type, shared by all forms on a page (a champion has five containers).
const schemas = new Map<string, Promise<RootSchema>>()

export function loadSchema(type: string): Promise<RootSchema> {
  if (!schemas.has(type)) {
    const request = axios.get<RootSchema>(`/admin/${type}/schema`).then(({ data }) => data)
    request.catch(() => schemas.delete(type))  // so the next form tries again
    schemas.set(type, request)
  }
  return schemas.get(type)!
}

export const provideRoot = (root: RootSchema) => provide(ROOT, root)

// The fields only mount once SchemaForm has its schema, so the root is always there.
export const useRoot = (): RootSchema => inject(ROOT)!

// The last focused formula field, so a click on a named value can insert it at its cursor.
export interface FormulaTarget { from: string | null, insert: (text: string) => void }

// Page-wide: the buffs, named values, icons and missiles come from the whole document, and the target can be in any form.
// `spells` are the champion's spells an extra ability can take its data from, loaded once by the page.
export interface EditorContext {
  buffs: ComputedRef<string[]>
  values: ComputedRef<NamedValue[]>
  icons: ComputedRef<Record<string, JsonObject>>
  missiles: ComputedRef<MissileChoice[]>
  spells: ShallowRef<SpellChoice[]>
  target: ShallowRef<FormulaTarget | null>
}

const EDITOR: InjectionKey<EditorContext> = Symbol('editor')
const SLOT: InjectionKey<string | null> = Symbol('container slot')

export function provideEditor(type: string, document: Ref<JsonObject | null>): EditorContext {
  const context: EditorContext = {
    buffs: computed(() => documentBuffs(document.value)),
    values: computed(() => namedValues(type, document.value)),
    icons: computed(() => iconsOf(document.value)),
    missiles: computed(() => missileChoices(document.value)),
    spells: shallowRef([]),
    target: shallowRef(null),
  }
  provide(EDITOR, context)
  return context
}

function iconsOf(document: JsonObject | null): Record<string, JsonObject> {
  const icons = document?.icons
  return isObject(icons) ? Object.fromEntries(Object.entries(icons).filter(([, image]) => isObject(image))) as
    Record<string, JsonObject> : {}
}

export function useEditor(): EditorContext {
  const context = inject(EDITOR)
  if (!context) throw new Error('SchemaForm needs provideEditor() on its page')
  return context
}

// Which container a form edits (`q`, `passive`): its own named values are read bare, the others with a prefix.
export const provideSlot = (slot: string | null) => provide(SLOT, slot)
export const useSlot = (): string | null => inject(SLOT, null)
