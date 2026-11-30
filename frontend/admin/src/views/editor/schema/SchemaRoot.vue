<template>
  <SchemaField :node="node" :model-value="modelValue" :original="original" @update:model-value="emit('update:modelValue', $event)" />
</template>

<script setup lang="ts">
import type { Json, RootSchema, SchemaNode } from '@/utils/schema'
import { provideRoot } from './context'
import SchemaField from './SchemaField.vue'

// provide() only works during setup, and SchemaForm gets its schema later, so this child provides it.
const props = defineProps<{ root: RootSchema, node: SchemaNode, modelValue: Json, original: Json | undefined }>()
const emit = defineEmits<{ 'update:modelValue': [value: Json] }>()
provideRoot(props.root)
</script>
