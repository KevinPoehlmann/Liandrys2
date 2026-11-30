<template>
  <div class="space-y-1 pt-1">
    <div v-for="[key, entry] in entries" :key="key" class="grid grid-cols-[minmax(8rem,13rem)_1fr_auto] gap-2 items-start">
      <span v-if="readOnly" class="text-sm text-gray-700 break-all">{{ key }}</span>
      <select v-else-if="keyOptions" :value="key" :class="INPUT" @change="rename(key, target($event).value)">
        <option v-for="option in keyOptions" :key="option" :value="option"
                :disabled="option !== key && option in value">{{ option }}</option>
      </select>
      <input v-else :value="key" :class="INPUT" @change="rename(key, target($event).value)" />
      <SchemaField :node="valueNode" :model-value="entry" :original="originalOf(key)" :read-only="readOnly"
                   @update:model-value="set(key, $event)" />
      <button v-if="!readOnly" type="button" title="Remove" class="text-xs text-red-600 pt-1" @click="remove(key)">✕</button>
    </div>
    <p v-if="readOnly && !entries.length" class="text-sm text-gray-400">—</p>
    <button v-if="!readOnly && freeKey" type="button" class="text-sm text-blue-600 hover:underline" @click="add">
      + add
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { defaultFor, isObject } from '@/utils/schema'
import type { Json, JsonObject, SchemaNode } from '@/utils/schema'
import { useRoot } from './context'
import SchemaField from './SchemaField.vue'

const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const INPUT = 'w-full px-2 py-1 border rounded text-sm'
const target = (event: Event) => event.target as HTMLInputElement

const value = computed<JsonObject>(() => isObject(props.modelValue) ? props.modelValue : {})
const entries = computed(() => Object.entries(value.value))
const valueNode = computed<SchemaNode>(() => typeof props.schema.additionalProperties === 'object'
  ? props.schema.additionalProperties : {})
// Enum keys (Buff.replaces: slot → extra ability) are picked from their list; free keys are typed.
const keyOptions = computed(() => props.schema.propertyNames?.enum)
const freeKey = computed(() => keyOptions.value
  ? keyOptions.value.find(option => !(option in value.value))
  : uniqueKey('new_key'))

function uniqueKey(base: string): string {
  let key = base
  for (let n = 2; key in value.value; n++) key = `${base}_${n}`
  return key
}

// A new or renamed key has no stored value; the dict's heading marks it as changed.
const originalOf = (key: string): Json | undefined => isObject(props.original) ? props.original[key] : undefined
const emitValue = (next: JsonObject) => emit('update:modelValue', next)
const set = (key: string, entry: Json) => emitValue({ ...value.value, [key]: entry })
const add = () => emitValue({ ...value.value, [freeKey.value!]: defaultFor(valueNode.value, root) })
const remove = (key: string) => emitValue(Object.fromEntries(entries.value.filter(([old]) => old !== key)))

// Keeps the order; a key that is taken already or empty is refused and the input shows the old key again.
function rename(key: string, newKey: string) {
  if (newKey === key) return
  if (!newKey || newKey in value.value) {
    emitValue({ ...value.value })
    return
  }
  emitValue(Object.fromEntries(entries.value.map(([old, entry]) => [old === key ? newKey : old, entry])))
}
</script>
