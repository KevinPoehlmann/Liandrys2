<template>
  <div class="space-y-2">
    <select :value="type" :disabled="readOnly" class="px-2 py-1 border rounded text-sm font-medium"
            @change="switchTo">
      <option v-if="!variant" :value="type">{{ type }} (unknown)</option>
      <option v-for="option in types" :key="option" :value="option">{{ option }}</option>
    </select>
    <SchemaField v-if="variant" :node="variant" :model-value="modelValue" :original="sameType" :read-only="readOnly"
                 @update:model-value="emit('update:modelValue', $event)" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { defaultFor, isObject, unionTypes, unionVariant } from '@/utils/schema'
import type { Json, SchemaNode } from '@/utils/schema'
import { useRoot } from './context'
import SchemaField from './SchemaField.vue'

// A discriminated union (the rule actions): the discriminator picks the model, a new type starts empty.
const props = defineProps<{ schema: SchemaNode, modelValue: Json, original?: Json | undefined, readOnly: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
const root = useRoot()

const types = computed(() => unionTypes(props.schema))
const typeOf = (value: Json | undefined) => {
  const discriminator = isObject(value) ? value[props.schema.discriminator!.propertyName] : null
  return typeof discriminator === 'string' ? discriminator : ''
}
const type = computed(() => typeOf(props.modelValue))
// After a type switch the stored action is another model; its fields would all look changed, so none are marked.
const sameType = computed(() => typeOf(props.original) === type.value ? props.original : undefined)
const variant = computed(() => types.value.includes(type.value) ? unionVariant(props.schema, type.value) : null)

function switchTo(event: Event) {
  const newType = (event.target as HTMLSelectElement).value
  emit('update:modelValue', defaultFor(unionVariant(props.schema, newType), root))
}
</script>
