<template>
  <div class="space-y-2">
    <p v-if="description" class="text-xs text-gray-500">{{ description }}</p>
    <div v-if="inline.length" class="grid grid-cols-[minmax(8rem,13rem)_1fr] gap-x-3 gap-y-1 items-center">
      <template v-for="field in inline" :key="field.name">
        <label class="text-sm text-gray-700" :title="field.description">{{ field.label }}</label>
        <SchemaField :node="field.node" :model-value="valueOf(field)" :original="originalOf(field)"
                     :read-only="readOnly" @update:model-value="set(field.name, $event)" />
      </template>
    </div>
    <fieldset v-for="field in framed" :key="field.name" :data-crumb="field.label" class="border rounded px-3 pb-2">
      <legend class="px-1 text-sm font-medium" :title="field.description">
        {{ field.label }}
        <ChangeMark v-if="tracked" :value="valueOf(field)" :original="originalOf(field)" :read-only="readOnly"
                    @revert="set(field.name, $event)" />
      </legend>
      <SchemaField :node="field.node" :model-value="valueOf(field)" :original="originalOf(field)"
                   :read-only="readOnly" @update:model-value="set(field.name, $event)" />
    </fieldset>
    <details v-for="field in collapsible" :key="field.name" :open="hasContent(valueOf(field))"
             :data-crumb="field.label" class="border rounded">
      <summary class="px-3 py-1 cursor-pointer text-sm font-medium" :title="field.description">
        {{ field.label }} <span class="text-gray-500 font-normal">{{ countOf(valueOf(field)) }}</span>
        <ChangeMark v-if="tracked" :value="valueOf(field)" :original="originalOf(field)" :read-only="readOnly"
                    @revert="set(field.name, $event)" />
      </summary>
      <div class="px-3 pb-2">
        <SchemaField :node="field.node" :model-value="valueOf(field)" :original="originalOf(field)"
                     :read-only="readOnly" @update:model-value="set(field.name, $event)" />
      </div>
    </details>
    <button v-if="unsetCount" type="button" class="text-xs text-blue-600 hover:underline" @click="showUnset = !showUnset">
      {{ showUnset ? 'hide fields at their default' : `+ ${unsetCount} field${unsetCount === 1 ? '' : 's'} at their default` }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

import { isEqual, isUnset } from '@/utils/diff'
import { defaultFor, descriptionOf, isObject, kindOf, labelFor, resolve } from '@/utils/schema'
import type { Json, SchemaNode } from '@/utils/schema'
import ChangeMark from './ChangeMark.vue'
import { useRoot } from './context'
import SchemaField from './SchemaField.vue'

interface Field { name: string, label: string, description?: string, node: SchemaNode, resolved: SchemaNode, layout: Layout }
type Layout = 'hidden' | 'inline' | 'framed' | 'collapsible'

const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const value = computed(() => isObject(props.modelValue) ? props.modelValue : {})
const description = computed(() => descriptionOf(props.schema))
const fields = computed<Field[]>(() => Object.entries(props.schema.properties ?? {}).map(([name, node]) => {
  const resolved = resolve(node, root)
  return { name, node, resolved, label: labelFor(name), description: descriptionOf(resolved), layout: layoutOf(resolved) }
}))
// Fields nobody filled in hide behind one click, unless they differ from the stored value (a reset to the default).
// `validated` is what a reviewer sets last, so it stays visible while it is still false.
const ALWAYS_SHOWN = new Set(['validated'])
const showUnset = ref(false)
const unset = computed(() => new Set(fields.value.filter(field => field.layout !== 'hidden' && !ALWAYS_SHOWN.has(field.name)
  && isUnset(field.resolved, valueOf(field))
  && (!tracked.value || isEqual(originalOf(field) ?? valueOf(field), valueOf(field)))).map(field => field.name)))
const unsetCount = computed(() => unset.value.size)
const shown = computed(() => fields.value.filter(field => showUnset.value || !unset.value.has(field.name)))
const inline = computed(() => shown.value.filter(field => field.layout === 'inline'))
const framed = computed(() => shown.value.filter(field => field.layout === 'framed'))
const collapsible = computed(() => shown.value.filter(field => field.layout === 'collapsible'))

// The discriminator (`type_`) is shown by the union's select. A required object (an action's `props`) is always
// there, so it gets a frame instead of a click; lists, dicts and optional objects collapse.
function layoutOf(schema: SchemaNode): Layout {
  const kind = kindOf(schema)
  if (kind === 'constant') return 'hidden'
  if (kind === 'object' && !schema.nullable) return 'framed'
  return ['object', 'list', 'dict', 'union'].includes(kind) ? 'collapsible' : 'inline'
}

const valueOf = (field: Field): Json => field.name in value.value ? value.value[field.name]! : defaultFor(field.node, root)
// Inside an entry that isn't stored yet, the entry's own mark says "new"; its fields stay unmarked.
const tracked = computed(() => props.original !== undefined)
const originalOf = (field: Field): Json | undefined => isObject(props.original) ? props.original[field.name] : undefined
const set = (name: string, fieldValue: Json) => emit('update:modelValue', { ...value.value, [name]: fieldValue })

const sizeOf = (fieldValue: Json) => Array.isArray(fieldValue) ? fieldValue.length
  : isObject(fieldValue) ? Object.keys(fieldValue).length : null
const hasContent = (fieldValue: Json) => fieldValue !== null && sizeOf(fieldValue) !== 0
const countOf = (fieldValue: Json) => fieldValue === null ? 'none' : Array.isArray(fieldValue) ? `(${fieldValue.length})` : ''
</script>
