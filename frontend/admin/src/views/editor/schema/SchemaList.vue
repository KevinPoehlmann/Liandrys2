<template>
  <div class="space-y-1 pt-1">
    <div v-for="(item, index) in items" :key="index" class="flex items-start gap-2">
      <details v-if="nested" open :data-crumb="crumbOf(item, index)" class="flex-1 min-w-0 border rounded bg-gray-50">
        <summary class="px-2 py-1 cursor-pointer text-sm">
          <span class="text-gray-500">#{{ index + 1 }}</span> {{ summaryOf(item) }}
          <ChangeMark v-if="tracked" :value="item" :original="originalAt(index)" :read-only="readOnly"
                      @revert="set(index, $event)" />
        </summary>
        <div class="px-2 pb-2">
          <SchemaField :node="itemNode" :model-value="item" :original="originalAt(index)" :read-only="readOnly"
                       @update:model-value="set(index, $event)" />
        </div>
      </details>
      <div v-else class="flex-1 min-w-0 flex items-start gap-1">
        <div class="flex-1 min-w-0">
          <SchemaField :node="itemNode" :model-value="item" :original="originalAt(index)" :read-only="readOnly"
                       @update:model-value="set(index, $event)" />
        </div>
        <ChangeMark v-if="tracked && originalAt(index) === undefined" :value="item" :original="undefined" />
      </div>
      <div v-if="!readOnly" class="flex gap-1 text-xs pt-1">
        <button type="button" title="Move up" :disabled="index === 0" class="disabled:opacity-30"
                @click="move(index, -1)">↑</button>
        <button type="button" title="Move down" :disabled="index === items.length - 1" class="disabled:opacity-30"
                @click="move(index, 1)">↓</button>
        <button type="button" title="Remove" class="text-red-600" @click="remove(index)">✕</button>
      </div>
    </div>
    <p v-if="readOnly && !items.length" class="text-sm text-gray-400">—</p>
    <button v-if="!readOnly" type="button" class="text-sm text-blue-600 hover:underline" @click="add">+ add</button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { crumbOf, defaultFor, kindOf, resolve, summaryOf } from '@/utils/schema'
import type { Json, SchemaNode } from '@/utils/schema'
import ChangeMark from './ChangeMark.vue'
import { useRoot } from './context'
import SchemaField from './SchemaField.vue'

const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const items = computed<Json[]>(() => Array.isArray(props.modelValue) ? props.modelValue : [])
const itemNode = computed<SchemaNode>(() => props.schema.items ?? {})
const nested = computed(() => ['object', 'union', 'list', 'dict'].includes(kindOf(resolve(itemNode.value, root))))

// Compared by position: an entry moved up counts as changed in both places, like in the save dialog.
const tracked = computed(() => props.original !== undefined)
const originalAt = (index: number): Json | undefined => Array.isArray(props.original) ? props.original[index] : undefined
const emitItems = (next: Json[]) => emit('update:modelValue', next)
const set = (index: number, item: Json) => emitItems(items.value.map((old, i) => i === index ? item : old))
const remove = (index: number) => emitItems(items.value.filter((_, i) => i !== index))
const add = () => emitItems([...items.value, defaultFor(itemNode.value, root)])

function move(index: number, step: number) {
  const next = [...items.value]
  const [item] = next.splice(index, 1)
  next.splice(index + step, 0, item!)
  emitItems(next)
}
</script>
