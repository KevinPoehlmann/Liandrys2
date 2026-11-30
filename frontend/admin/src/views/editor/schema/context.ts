import axios from 'axios'
import { inject, provide } from 'vue'
import type { InjectionKey } from 'vue'

import type { RootSchema } from '@/utils/schema'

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
