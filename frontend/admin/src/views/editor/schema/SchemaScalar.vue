<template>
  <span v-if="kind === 'constant'" class="text-sm">{{ modelValue }}</span>
  <input v-else-if="kind === 'boolean'" type="checkbox" :checked="Boolean(modelValue)" :disabled="readOnly"
         @change="emit('update:modelValue', target($event).checked)" />
  <p v-else-if="readOnly" class="text-sm whitespace-pre-wrap break-words">
    <span v-if="modelValue === null || modelValue === ''" class="text-gray-400">—</span>
    <template v-else>{{ modelValue }}</template>
  </p>
  <select v-else-if="kind === 'enum'" :value="modelValue ?? ''" :class="INPUT" @change="pick">
    <option v-if="schema.nullable" value="">—</option>
    <option v-for="option in schema.enum" :key="option" :value="option">{{ option }}</option>
  </select>
  <input v-else-if="kind === 'number' || kind === 'integer'" type="number" :value="modelValue" :class="INPUT"
         :step="kind === 'integer' ? 1 : 'any'" :min="schema.minimum ?? schema.exclusiveMinimum"
         :max="schema.maximum ?? schema.exclusiveMaximum" @change="setNumber" />
  <input v-else-if="kind === 'string'" :value="modelValue" :class="INPUT"
         @input="emit('update:modelValue', target($event).value)" />
  <SchemaFormula v-else-if="kind === 'formula'" :model-value="String(modelValue ?? '')"
                 @update:model-value="emit('update:modelValue', $event)" />
  <SchemaBuff v-else-if="kind === 'buff'" :model-value="String(modelValue ?? '')"
              @update:model-value="emit('update:modelValue', $event)" />
  <SchemaSpell v-else-if="kind === 'spell'" :model-value="String(modelValue ?? '')"
               @update:model-value="emit('update:modelValue', $event)" />
  <SchemaMissile v-else-if="kind === 'missile'" :model-value="String(modelValue ?? '')"
                 @update:model-value="emit('update:modelValue', $event)" />
  <SchemaIcon v-else-if="kind === 'icon'" :model-value="String(modelValue ?? '')"
              @update:model-value="emit('update:modelValue', $event)" />
  <pre v-else class="text-xs bg-gray-100 rounded p-1">{{ JSON.stringify(modelValue) }}</pre>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { kindOf } from '@/utils/schema'
import type { Json, SchemaNode } from '@/utils/schema'
import SchemaBuff from './SchemaBuff.vue'
import SchemaFormula from './SchemaFormula.vue'
import SchemaIcon from './SchemaIcon.vue'
import SchemaMissile from './SchemaMissile.vue'
import SchemaSpell from './SchemaSpell.vue'

const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()

const INPUT = 'w-full px-2 py-1 border rounded text-sm'
const kind = computed(() => kindOf(props.schema))
const target = (event: Event) => event.target as HTMLInputElement

function pick(event: Event) {
  const { value } = target(event)
  emit('update:modelValue', value === '' && props.schema.nullable ? null : value)
}

// On change, not on input: while typing, an emptied field would otherwise jump to 0.
function setNumber(event: Event) {
  const input = target(event)
  const number = kind.value === 'integer' ? parseInt(input.value, 10) : parseFloat(input.value)
  if (Number.isFinite(number)) emit('update:modelValue', number)
  else if (props.schema.nullable) emit('update:modelValue', null)
  else input.value = String(props.modelValue)
}
</script>
