<template>
  <div class="flex items-start gap-2">
    <select :value="selected" :disabled="readOnly" class="px-2 py-1 border rounded text-sm"
            @change="switchTo">
      <option v-for="(option, index) in options" :key="index" :value="index">{{ nameOf(option) }}</option>
    </select>
    <div class="flex-1 min-w-0">
      <SchemaField :node="current" :model-value="modelValue" :original="original" :read-only="readOnly"
                   @update:model-value="emit('update:modelValue', $event)" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { defaultFor, matchingOption, resolve } from '@/utils/schema'
import type { Json, SchemaNode } from '@/utils/schema'
import { useRoot } from './context'
import SchemaField from './SchemaField.vue'

// An anyOf without a discriminator (Input.default: one number or one per rank); the value's type picks the option.
const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const options = computed(() => props.schema.anyOf ?? [])
const selected = computed(() => matchingOption(options.value, props.modelValue, root))
const current = computed<SchemaNode>(() => options.value[selected.value] ?? {})
const nameOf = (option: SchemaNode) => {
  const { type } = resolve(option, root)
  return type === 'array' ? 'list' : type ?? 'value'
}

function switchTo(event: Event) {
  const option = options.value[Number((event.target as HTMLSelectElement).value)]
  if (option) emit('update:modelValue', defaultFor(option, root))
}
</script>
